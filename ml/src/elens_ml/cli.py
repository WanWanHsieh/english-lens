"""命令列入口：`elens-ml synth`、`train`、`evaluate`、`real-lines`、`bmod-lines`。"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from elens_ml.synth.corpus import TextSampler, load_sentences, load_toeic_examples
from elens_ml.synth.dataset import generate, make_preview
from elens_ml.synth.fonts import FONT_SETS, default_font_dir, find_fonts
from elens_ml.synth.render import RenderConfig


def _ratio(text: str) -> float:
    value = float(text)
    if not 0 <= value <= 1:
        raise argparse.ArgumentTypeError("要介於 0 到 1 之間")
    return value


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="elens-ml")
    commands = parser.add_subparsers(dest="command", required=True)

    synth = commands.add_parser("synth", help="產生合成文字行圖片")
    synth.add_argument("--out", type=Path, required=True, help="輸出資料夾")
    synth.add_argument("--count", type=int, default=200, help="圖片張數")
    synth.add_argument("--seed", type=int, default=0, help="亂數種子（相同種子產生相同資料）")
    synth.add_argument("--font-dir", type=Path, default=None, help="字型資料夾")
    synth.add_argument(
        "--font-set", choices=sorted(FONT_SETS), default="print", help="字型組：印刷體或手寫風"
    )
    synth.add_argument(
        "--upper-ratio", type=_ratio, default=None, help="轉成全大寫的比例（預設 0.03）"
    )
    synth.add_argument("--no-augment", action="store_true", help="不加干擾，只畫乾淨文字")
    synth.add_argument("--preview", action="store_true", help="另外輸出 preview.png")

    train = commands.add_parser("train", help="訓練 CRNN 文字辨識模型")
    train.add_argument(
        "--train", type=Path, nargs="+", required=True, help="訓練資料夾，可給多個混在一起訓練"
    )
    train.add_argument("--val", type=Path, nargs="+", required=True, help="驗證資料夾，可給多個")
    train.add_argument("--out", type=Path, default=Path("models/crnn.keras"), help="模型檔")
    train.add_argument("--logdir", type=Path, default=Path("logs/crnn"), help="TensorBoard 紀錄")
    train.add_argument("--epochs", type=int, default=10)
    train.add_argument("--batch-size", type=int, default=64)
    train.add_argument("--lr", type=float, default=1e-3, help="學習率")
    train.add_argument("--init-from", type=Path, default=None, help="從既有模型接著訓練")

    evaluate = commands.add_parser("evaluate", help="比較 CRNN 與 Tesseract 的辨識錯誤率")
    evaluate.add_argument("--data", type=Path, required=True, help="含 labels.tsv 的資料夾")
    evaluate.add_argument("--model", type=Path, default=Path("models/crnn.keras"))
    evaluate.add_argument("--limit", type=int, default=None, help="只取前幾筆")
    evaluate.add_argument("--report", type=Path, default=None, help="逐行結果輸出成 TSV")
    evaluate.add_argument("--no-tesseract", action="store_true", help="只評估 CRNN")
    evaluate.add_argument(
        "--lexicon",
        type=Path,
        default=None,
        help="字典檔（dictionary.sqlite）；給了就多評估「CRNN＋單字表修正」",
    )
    evaluate.add_argument(
        "--bonus", type=float, default=None, help="單字表修正的加分（預設內建值）"
    )

    real = commands.add_parser("real-lines", help="把真實照片切成一行一張，產生草稿答案與校對頁")
    real.add_argument("--photos", type=Path, default=Path("data/real/raw"), help="照片資料夾")
    real.add_argument("--out", type=Path, default=Path("data/real/lines"), help="輸出資料夾")
    real.add_argument("--force", action="store_true", help="覆蓋已存在（可能已校對）的 labels.tsv")

    bmod = commands.add_parser("bmod-lines", help="從 B-MOD 手機照片資料集抽樣文字行")
    bmod.add_argument(
        "--root", type=Path, required=True, help="放 b-mod_lines.zip 與清單檔的資料夾"
    )
    bmod.add_argument("--list", required=True, help="清單檔名，例如 valid.easy、train.hard")
    bmod.add_argument("--count", type=int, required=True, help="抽幾行")
    bmod.add_argument("--out", type=Path, required=True, help="輸出資料夾")
    bmod.add_argument("--seed", type=int, default=0)
    bmod.add_argument("--max-chars", type=int, default=None, help="只取這個字數以內的行")
    bmod.add_argument(
        "--exclude", type=Path, nargs="*", default=[], help="排除這些資料夾已經用到的文字"
    )
    return parser


def _run_synth(args: argparse.Namespace) -> None:
    fonts = find_fonts(args.font_dir or default_font_dir(), FONT_SETS[args.font_set])
    sentences = load_sentences()
    sampler = TextSampler(sentences, extra_sentences=load_toeic_examples())
    if args.upper_ratio is not None:
        # 標題式大寫和全大寫共用比例上限，全大寫調高時把標題式讓出來
        title_ratio = min(sampler.title_ratio, 1 - args.upper_ratio)
        sampler = replace(sampler, upper_ratio=args.upper_ratio, title_ratio=title_ratio)
    labels_path = generate(
        args.out,
        args.count,
        fonts=fonts,
        sampler=sampler,
        seed=args.seed,
        config=RenderConfig(augment=not args.no_augment),
    )
    print(f"字型 {len(fonts)} 種、文字段落 {len(sentences)} 段")
    print(f"已產生 {args.count} 張圖片：{labels_path}")
    if args.preview:
        print(f"預覽圖：{make_preview(args.out)}")


def _run_train(args: argparse.Namespace) -> None:
    # TensorFlow 載入要好幾秒，只有 train 指令才匯入
    from elens_ml.train import TrainConfig, train

    train(
        TrainConfig(
            train_dirs=tuple(args.train),
            val_dirs=tuple(args.val),
            out_path=args.out,
            log_dir=args.logdir,
            epochs=args.epochs,
            batch_size=args.batch_size,
            learning_rate=args.lr,
            init_from=args.init_from,
        )
    )


def _run_evaluate(args: argparse.Namespace) -> None:
    from elens_ml.evaluate import (
        EngineResult,
        crnn_recognizer,
        evaluate_engine,
        find_tesseract,
        load_lines,
        tesseract_recognizer,
        write_report,
    )

    paths, references = load_lines(args.data, args.limit)
    results: list[EngineResult] = [
        evaluate_engine("crnn", crnn_recognizer(args.model), paths, references)
    ]
    if args.bonus is not None and args.lexicon is None:
        raise SystemExit("--bonus 要和 --lexicon 一起用")
    if args.lexicon is not None:
        from elens_ml.lexicon import DEFAULT_BONUS, load_lexicon

        bonus = DEFAULT_BONUS if args.bonus is None else args.bonus
        recognizer = crnn_recognizer(args.model, lexicon=load_lexicon(args.lexicon), bonus=bonus)
        results.append(evaluate_engine("crnn+lexicon", recognizer, paths, references))
    if not args.no_tesseract:
        executable = find_tesseract()
        if executable is None:
            raise SystemExit("找不到 Tesseract；請先安裝，或設定環境變數 TESSERACT_CMD")
        results.append(
            evaluate_engine("tesseract", tesseract_recognizer(executable), paths, references)
        )

    print(f"{len(paths)} 行文字：{args.data}")
    for result in results:
        print(
            f"  {result.name:<10} CER {result.cer:7.2%}  WER {result.wer:7.2%}  "
            f"每行 {result.seconds_per_line * 1000:6.1f} ms"
        )
    if args.report:
        write_report(args.report, paths, references, results)
        print(f"逐行結果：{args.report}")


def _run_real_lines(args: argparse.Namespace) -> None:
    from elens_ml.evaluate import find_tesseract
    from elens_ml.real import REVIEW_FILE, extract_lines

    executable = find_tesseract()
    if executable is None:
        raise SystemExit("找不到 Tesseract；請先安裝，或設定環境變數 TESSERACT_CMD")
    count = extract_lines(args.photos, args.out, executable, force=args.force)
    print(f"切出 {count} 行：{args.out}")
    print(f"請用瀏覽器打開 {args.out / REVIEW_FILE} 逐行修正，下載的 labels.tsv 覆蓋原本的檔案")


def _run_bmod_lines(args: argparse.Namespace) -> None:
    from elens_ml.bmod import build_set

    count = build_set(
        args.root,
        args.list,
        args.count,
        args.out,
        seed=args.seed,
        max_chars=args.max_chars,
        exclude_dirs=args.exclude,
    )
    print(f"抽出 {count} 行：{args.out}")


def main(argv: Sequence[str] | None = None) -> None:
    args = _build_parser().parse_args(argv)
    if args.command == "synth":
        _run_synth(args)
    elif args.command == "train":
        _run_train(args)
    elif args.command == "evaluate":
        _run_evaluate(args)
    elif args.command == "real-lines":
        _run_real_lines(args)
    elif args.command == "bmod-lines":
        _run_bmod_lines(args)
