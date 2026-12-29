"""LabelImg YOLO 检测框增强。安装依赖：python -m pip install albumentations==2.0.8

直接运行时，读取脚本旁的“原始数据”文件夹。也可在 CMD 指定目录和每张生成的份数：
    python augment.py "D:\\原始数据" -n 5
"""

import argparse
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.setdefault("NO_ALBUMENTATIONS_UPDATE", "1")
import albumentations as A
import cv2
import numpy as np


# 在 PyCharm 中直接运行时，可修改下面两行。
INPUT_DIR = Path(__file__).resolve().parent / "原始数据"
COPIES = 5
IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}


def read_labels(path, class_count):
    """读取每行的类别编号、中心点 x/y、宽、高，允许空标注表示无目标。"""
    if not path.is_file():
        raise ValueError(f"缺少同名标注：{path}")
    boxes, ids = [], []
    for i, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            label, *coords = line.split()
            cls = int(label)
            x, y, w, h = map(float, coords)
        except ValueError as exc:
            raise ValueError(f"{path} 第 {i} 行应为：类别编号 x中心 y中心 宽 高") from exc
        if cls < 0 or (class_count is not None and cls >= class_count):
            raise ValueError(f"{path} 第 {i} 行类别编号无效：{cls}")
        # 容许 LabelImg 写入六位小数时，贴边框出现的微小舍入误差。
        for center, size in ((x, w), (y, h)):
            if not (0 < size <= 1 and -1e-6 <= center - size/2 and center + size/2 <= 1.000001):
                raise ValueError(f"{path} 第 {i} 行标注框越界或尺寸无效")
        ids.append(cls)
        boxes.append([x, y, w, h])
    return boxes, ids


def augment(src, out, copies, flip, seed):
    images = src / "images" if (src / "images").is_dir() else src
    labels = src / "labels" if (src / "labels").is_dir() else images
    photos = sorted(p for p in images.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_TYPES)
    if not photos:
        raise ValueError(f"没有找到图片：{images}")
    stems = [p.stem.casefold() for p in photos]
    if len(stems) != len(set(stems)) or "classes" in stems:
        raise ValueError("图片主文件名不能重复，也不能命名为 classes，以免混淆标注。")

    class_count = None
    for folder in (labels, src, images):
        classes = folder / "classes.txt"
        if classes.is_file():
            names = classes.read_text(encoding="utf-8-sig").splitlines()
            if not names or any(not name.strip() for name in names):
                raise ValueError(f"请检查类别列表，存在空类别：{classes}")
            class_count = len(names)
            shutil.copyfile(classes, out / "classes.txt")
            break

    # 只缩小、不裁剪，保留四排触点。图像和标注共用同一次随机变换。
    transform = A.Compose([
        A.HorizontalFlip(p=0.5 if flip else 0),
        A.Affine(scale=(0.90, 0.99), keep_ratio=True, fill=(114, 114, 114), p=1),
        A.RandomBrightnessContrast(brightness_limit=0.12, contrast_limit=0.15, p=1),
        A.HueSaturationValue(hue_shift_limit=3, sat_shift_limit=10, val_shift_limit=0, p=0.5),
    ], bbox_params=A.BboxParams(format="yolo", label_fields=["ids"], clip=True), seed=seed)

    for index, photo in enumerate(photos, 1):
        boxes, ids = read_labels(labels / (photo.stem + ".txt"), class_count)
        # 通过字节读写，兼容 Windows 中文路径。
        image = cv2.imdecode(np.fromfile(photo, np.uint8), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
        if image is None:
            raise ValueError(f"无法读取图片：{photo}")
        for n in range(1, copies + 1):
            result = transform(image=image, bboxes=boxes, ids=ids)
            if len(result["bboxes"]) != len(boxes) or list(result["ids"]) != ids:
                raise ValueError(f"{photo.name} 增强后目标数量或类别发生变化，已停止。")
            name = f"{photo.stem}_aug_{n:03d}"
            ok, data = cv2.imencode(".jpg", result["image"], [cv2.IMWRITE_JPEG_QUALITY, 95])
            if not ok:
                raise ValueError(f"图片编码失败：{photo.name}")
            data.tofile(out / (name + ".jpg"))
            lines = [f"{int(cls)} " + " ".join(f"{v:.8f}" for v in box) + "\n"
                     for cls, box in zip(result["ids"], result["bboxes"])]
            (out / (name + ".txt")).write_text("".join(lines), encoding="utf-8")
        print(f"[{index}/{len(photos)}] {photo.name} → {copies} 组")
    return len(photos) * copies


def main():
    parser = argparse.ArgumentParser(description="批量生成增强图片与同名 YOLO 标注，不划分数据集。")
    parser.add_argument("source", nargs="?", type=Path, default=INPUT_DIR, help="原始数据目录")
    parser.add_argument("-n", "--copies", type=int, default=COPIES, help="每张原图生成几份")
    parser.add_argument("-o", "--output", type=Path, help="新输出目录，默认在原目录名后加 _增强")
    parser.add_argument("--no-flip", action="store_true", help="禁止左右翻转，适合有方向要求的类别")
    parser.add_argument("--seed", type=int, help="固定随机种子，便于复现实验")
    args = parser.parse_args()
    src = args.source.resolve()
    if not src.is_dir() or args.copies < 1:
        parser.error(f"请确认输入目录存在且份数至少为 1：{src}")
    dest = args.output.resolve() if args.output else src.with_name(src.name + "_增强")
    if dest.exists():
        parser.error(f"为避免覆盖，请用 -o 指定尚不存在的目录：{dest}")
    try:
        # 全部成功后再交付，避免中途出错时留下不完整的数据集。
        dest.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=dest.parent) as tmp:
            out = Path(tmp) / "output"
            out.mkdir()
            total = augment(src, out, args.copies, not args.no_flip, args.seed)
            out.rename(dest)
    except (OSError, ValueError, cv2.error) as exc:
        parser.error(str(exc))
    print(f"完成：新增 {total} 张图片和 {total} 个标注文件，保存在 {dest}")


if __name__ == "__main__":
    main()
