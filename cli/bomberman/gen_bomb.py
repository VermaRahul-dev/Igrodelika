from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw

CELL = 64

OUTLINE = (18, 20, 28, 255)
BODY = (42, 46, 62, 255)
BODY_DARK = (26, 29, 40, 255)
HIGHLIGHT = (120, 138, 175, 255)
CAP = (72, 78, 98, 255)
FUSE = (210, 175, 125, 255)
SPARK_OUTER = (255, 110, 25, 255)
SPARK_CORE = (255, 238, 95, 255)
DANGER_TINT = (225, 58, 52, 255)
SHADOW = (15, 18, 28, 90)


def draw_bomb_frame(frame_idx: int) -> Image.Image:
    img = Image.new('RGBA', (CELL, CELL), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Пульсация радиуса и лёгкий красный отлив на пике пульса
    pulse = [0, 2, 0, 3][frame_idx]
    is_hot = frame_idx in (1, 3)

    cx, cy = 31, 37
    r = 16 + pulse

    # Тень
    d.ellipse([cx - r + 2, 52, cx + r - 2, 59], fill=SHADOW)

    # Горлышко под фитиль
    d.rounded_rectangle([cx - 5, cy - r - 4, cx + 5, cy - r + 3], radius=2, fill=CAP, outline=OUTLINE, width=2)

    # Корпус бомбы
    body_col = DANGER_TINT if frame_idx == 3 else BODY
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=body_col, outline=OUTLINE, width=2)

    # Полумесяц тени и блик на корпусе
    d.arc([cx - r + 3, cy - r + 3, cx + r - 3, cy + r - 3], start=15, end=125, fill=BODY_DARK, width=4)
    d.ellipse([cx - r + 5, cy - r + 5, cx - r + 11, cy - r + 11], fill=HIGHLIGHT)

    # Изогнутый фитиль
    fuse_pts = [
        (cx, cy - r - 4),
        (cx + 4, cy - r - 10),
        (cx + 11, cy - r - 11),
    ]
    d.line(fuse_pts, fill=OUTLINE, width=4)
    d.line(fuse_pts, fill=FUSE, width=2)

    # Искра на кончике фитиля (вращается и меняет размер по кадрам)
    sx, sy = fuse_pts[-1]
    spark_r = 6 if is_hot else 4
    angle_off = frame_idx * (math.pi / 4.0)

    # Лучи искры
    for i in range(4):
        ang = angle_off + i * (math.pi / 2.0)
        ex = sx + math.cos(ang) * (spark_r + 3)
        ey = sy + math.sin(ang) * (spark_r + 3)
        d.line([(sx, sy), (ex, ey)], fill=SPARK_OUTER, width=2)

    d.ellipse([sx - spark_r, sy - spark_r, sx + spark_r, sy + spark_r], fill=SPARK_OUTER)
    d.ellipse([sx - spark_r + 2, sy - spark_r + 2, sx + spark_r - 2, sy + spark_r - 2], fill=SPARK_CORE)

    return img


def main() -> None:
    out_dir = Path(__file__).resolve().parent / 'assets' / 'textures'
    out_dir.mkdir(parents=True, exist_ok=True)

    sheet = Image.new('RGBA', (CELL * 4, CELL), (0, 0, 0, 0))
    for i in range(4):
        sheet.paste(draw_bomb_frame(i), (i * CELL, 0))

    out_path = out_dir / 'bomb_sheet.png'
    sheet.save(out_path)
    print(f'Сохранено: {out_path}')


if __name__ == '__main__':
    main()
