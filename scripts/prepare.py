"""Validate the dataset, cache its derived artifacts, and prepare MkDocs pages."""
import csv
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

DATA = Path("data/lcp.jsonl")
DECLARATION = Path("data/manifest.json")
CACHE = Path(".cache/results")
ASSETS = Path("docs/assets")
PROFILES = {"fast": "Быстрый", "limited": "Ограниченный"}
PRODUCTS = ("summary.csv", "lcp.png", "results.md", "summary.json")


def verify(source, manifest):
    if manifest["sha256"] != hashlib.sha256(source).hexdigest():
        raise ValueError("SHA-256 набора не совпадает с data/manifest.json")
    if manifest["schema"] != 1 or not re.fullmatch(r"v\d+\.\d+", manifest["version"]):
        raise ValueError("Неподдерживаемая схема или версия набора")
    pairs = defaultdict(dict)
    for line in source.splitlines():
        row = json.loads(line)
        profile, strategy, block, value = (row[k] for k in ("profile", "strategy", "block", "lcp_ms"))
        if profile not in PROFILES or strategy not in {"csr", "ssr"} or type(block) is not int:
            raise ValueError("Некорректная комбинация профиля, стратегии или блока")
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise ValueError("Некорректное значение LCP")
        pair = pairs[profile, block]
        if strategy in pair:
            raise ValueError("Дублирование записи стратегии в паре")
        pair[strategy] = value
    expected = {(profile, block) for profile in PROFILES for block in range(1, manifest["blocks"] + 1)}
    if (manifest["blocks"] < 1 or len(expected) * 2 != manifest["count"]
            or pairs.keys() != expected or any(len(pair) != 2 for pair in pairs.values())):
        raise ValueError("Набор должен содержать полные пары CSR и SSR")
    return pairs


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def formatted(number):
    return f"{number:.1f}".replace(".", ",")


def derive(folder, pairs):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    summaries = []
    for profile in PROFILES:
        rows = [pair for (name, _), pair in pairs.items() if profile == name]
        summaries.append({
            "profile": profile, "pairs": len(rows),
            "csr_median_ms": statistics.median(row["csr"] for row in rows),
            "ssr_median_ms": statistics.median(row["ssr"] for row in rows),
            "paired_median_ms": statistics.median(row["csr"] - row["ssr"] for row in rows),
        })
    write_json(folder / "summary.json", summaries)
    with (folder / "summary.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)
    fig, axis = plt.subplots(figsize=(7.1, 3.55), layout="constrained")
    values = [row["paired_median_ms"] for row in summaries]
    bars = axis.bar([PROFILES[row["profile"]] for row in summaries], values,
                    color=["#7e978d", "#244e45"], width=.52)
    axis.bar_label(bars, labels=[f"{formatted(value)} мс" for value in values], padding=5, fontsize=11)
    axis.axhline(250, linestyle="--", color="#80613b", linewidth=1.2, label="Практический порог")
    axis.set_ylim(min(0, 1.15 * min(values)), max(280, 1.2 * max(values)))
    axis.set_ylabel("Медианная разность LCP, мс")
    axis.yaxis.grid(alpha=.22)
    axis.set_axisbelow(True)
    axis.spines[["right", "top"]].set_visible(False)
    axis.legend(frameon=False, loc="upper left")
    fig.savefig(folder / "lcp.png", dpi=145, facecolor="#ffffff")
    plt.close(fig)
    cells = ["| Профиль | Пар | CSR, мс | SSR, мс | Разность в парах, мс |",
             "| --- | ---: | ---: | ---: | ---: |"]
    for row in summaries:
        values = [formatted(row[key]) for key in ("csr_median_ms", "ssr_median_ms", "paired_median_ms")]
        cells.append(f"| {PROFILES[row['profile']]} | {row['pairs']} | " + " | ".join(values) + " |")
    table = "\n".join(cells)
    (folder / "results.md").write_text(
        f"# Результаты измерений\n\n"
        f"На ограниченной сети медианная разность LCP в парах составила "
        f"**{formatted(summaries[1]['paired_median_ms'])} мс**.\n\n"
        "![Медианная разность LCP между CSR и SSR для двух профилей](assets/lcp.png)\n\n"
        "Пунктир отмечает заранее заданный порог для ограниченного профиля. "
        "Показатели CSR и SSR приведены как медианы отдельных режимов. "
        "Последний столбец рассчитан по разностям внутри блоков.\n\n"
        f"{table}\n\n"
        "[Скачать таблицу CSV](assets/summary.csv) · [Сведения о версии](version.md)\n",
        encoding="utf-8",
    )


def main():
    start = time.perf_counter()
    source, raw_manifest = DATA.read_bytes(), DECLARATION.read_bytes()
    manifest = json.loads(raw_manifest)
    pairs = verify(source, manifest)
    key = hashlib.sha256()
    for part in (source, raw_manifest, Path(__file__).read_bytes(), Path("requirements.lock").read_bytes(),
                 sys.version.encode(), platform.machine().encode()):
        key.update(len(part).to_bytes(8, "big"))
        key.update(part)
    digest = key.hexdigest()
    CACHE.mkdir(parents=True, exist_ok=True)
    cached = CACHE / digest
    hit = all((cached / name).is_file() for name in PRODUCTS)
    if not hit:
        with tempfile.TemporaryDirectory(dir=CACHE) as folder:
            fresh = Path(folder) / "artifacts"
            fresh.mkdir()
            derive(fresh, pairs)
            if not cached.exists():
                fresh.rename(cached)
            else:
                for filename in PRODUCTS:
                    (fresh / filename).replace(cached / filename)
    for name in PRODUCTS[:2]:
        shutil.copyfile(cached / name, ASSETS / name)
    shutil.copyfile(cached / "results.md", Path("docs/results.md"))
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    commit = os.getenv("GITHUB_SHA")
    if not commit:
        result = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True)
        commit = result.stdout.strip() or "локальная сборка без Git"
    meta = {**manifest, "site_commit": commit, "built_at_utc": stamp, "artifacts_key": digest,
            "summary": json.loads((cached / "summary.json").read_text())}
    write_json(ASSETS / "version.json", meta)
    Path("docs/version.md").write_text(
        "# Происхождение данных\n\n"
        f"- Версия набора: `{manifest['version']}`.\n"
        f"- Навигаций: {manifest['count']}. Блоков: {manifest['blocks']}.\n"
        f"- Коммит сайта: `{commit}`.\n"
        f"- Время сборки: `{stamp}` (UTC).\n"
        f"- SHA-256 опубликованного набора: `{manifest['sha256']}`.\n"
        f"- Исходная кампания ПР № 4: `{manifest['pr4_campaign']}`.\n"
        f"- Коммит стенда: `{manifest['pr4_commit']}`.\n\n"
        "[Метаданные JSON](assets/version.json) · [Результаты](results.md)\n",
        encoding="utf-8",
    )
    print(json.dumps({"cache": "hit" if hit else "miss", "prepare_seconds": round(time.perf_counter() - start, 4),
                      "dataset": manifest["version"], "records": manifest["count"]}))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError) as error:
        sys.exit(f"Проверка данных: {error}")
