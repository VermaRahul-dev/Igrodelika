from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw

CELL = 64

# Палитра классического аркадного Бомбермена
OUTLINE = (24, 26, 36, 255)
HELMET = (245, 248, 255, 255)
HELMET_SHADE = (205, 214, 232, 255)
VISOR = (255, 198, 178, 255)
VISOR_SHADE = (232, 162, 142, 255)
EYE = (22, 24, 34, 255)
SUIT = (52, 118, 235, 255)
SUIT_SHADE = (34, 82, 185, 255)
BELT = (35, 38, 52, 255)
BUCKLE = (255, 212, 58, 255)
PINK = (245, 92, 148, 255)
PINK_SHADE = (198, 56, 112, 255)
SHADOW = (15, 18, 28, 85)


def draw_bomberman_frame(direction: str, step: int) -> Image.Image:
    """
    direction: 'down' | 'up' | 'right'
    step: 0 (idle), 1 (left foot forward), 2 (right foot forward)
    """
    img = Image.new('RGBA', (CELL, CELL), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Лёгкое подпрыгивание корпуса при шаге
    bob = -2 if step in (1, 2) else 0
    cx = 32

    # Тень под ногами
    d.ellipse([cx - 14, 53, cx + 14, 60], fill=SHADOW)

    # --- НОГИ / БОТИНКИ ---
    if direction in ('down', 'up'):
        l_y = 48 + (-3 if step == 1 else (2 if step == 2 else 0))
        r_y = 48 + (2 if step == 1 else (-3 if step == 2 else 0))
        # Левый ботинок
        d.rounded_rectangle([cx - 12, l_y, cx - 2, l_y + 9], radius=4, fill=PINK, outline=OUTLINE, width=2)
        # Правый ботинок
        d.rounded_rectangle([cx + 2, r_y, cx + 12, r_y + 9], radius=4, fill=PINK, outline=OUTLINE, width=2)
    else:  # 'right'
        shift = -5 if step == 1 else (5 if step == 2 else 0)
        # Задняя нога
        d.rounded_rectangle([cx - 6 - shift, 48, cx + 5 - shift, 57], radius=4, fill=PINK_SHADE, outline=OUTLINE, width=2)
        # Передняя нога
        d.rounded_rectangle([cx - 4 + shift, 48, cx + 8 + shift, 57], radius=4, fill=PINK, outline=OUTLINE, width=2)

    # --- ТУЛОВИЩЕ (комбинезон + пояс) ---
    body_top = 33 + bob
    body_bot = 49 + bob
    d.rounded_rectangle([cx - 11, body_top, cx + 11, body_bot], radius=6, fill=SUIT, outline=OUTLINE, width=2)
    # Пояс
    d.rectangle([cx - 10, body_bot - 5, cx + 10, body_bot - 2], fill=BELT)
    if direction == 'down':
        d.rectangle([cx - 3, body_bot - 6, cx + 3, body_bot - 1], fill=BUCKLE, outline=OUTLINE, width=1)
    elif direction == 'right':
        d.rectangle([cx + 6, body_bot - 6, cx + 10, body_bot - 1], fill=BUCKLE, outline=OUTLINE, width=1)

    # --- РУКИ И ПЕРЧАТКИ ---
    if direction in ('down', 'up'):
        la_y = 37 + bob + (3 if step == 1 else (-2 if step == 2 else 0))
        ra_y = 37 + bob + (-2 if step == 1 else (3 if step == 2 else 0))
        d.ellipse([cx - 17, la_y, cx - 9, la_y + 8], fill=PINK, outline=OUTLINE, width=2)
        d.ellipse([cx + 9, ra_y, cx + 17, ra_y + 8], fill=PINK, outline=OUTLINE, width=2)
    else:  # 'right'
        arm_x = cx + (5 if step == 1 else (-4 if step == 2 else 1))
        d.ellipse([arm_x - 4, 38 + bob, arm_x + 5, 46 + bob], fill=PINK, outline=OUTLINE, width=2)

    # --- ГОЛОВА / ШЛЕМ ---
    head_top = 11 + bob
    head_bot = 35 + bob
    d.ellipse([cx - 15, head_top, cx + 15, head_bot], fill=HELMET, outline=OUTLINE, width=2)
    # Лёгкая тень снизу шлема
    d.arc([cx - 13, head_top + 2, cx + 13, head_bot - 2], start=20, end=160, fill=HELMET_SHADE, width=3)

    # Антенна с розовым шариком на макушке
    ant_x = cx if direction != 'right' else cx - 2
    d.line([(ant_x, head_top + 1), (ant_x, head_top - 4)], fill=OUTLINE, width=2)
    d.ellipse([ant_x - 4, head_top - 9, ant_x + 4, head_top - 2], fill=PINK, outline=OUTLINE, width=2)

    # Лицевая панель / забрало
    if direction == 'down':
        d.rounded_rectangle([cx - 10, head_top + 8, cx + 10, head_bot - 4], radius=5, fill=VISOR, outline=OUTLINE, width=2)
        # Вертикальные глаза
        d.rounded_rectangle([cx - 6, head_top + 11, cx - 3, head_top + 17], radius=1, fill=EYE)
        d.rounded_rectangle([cx + 3, head_top + 11, cx + 6, head_top + 17], radius=1, fill=EYE)
    elif direction == 'right':
        d.rounded_rectangle([cx + 1, head_top + 8, cx + 14, head_bot - 4], radius=5, fill=VISOR, outline=OUTLINE, width=2)
        d.rounded_rectangle([cx + 8, head_top + 11, cx + 11, head_top + 17], radius=1, fill=EYE)

    return img


def main() -> None:
    out_dir = Path(__file__).resolve().parent / 'assets' / 'textures'
    out_dir.mkdir(parents=True, exist_ok=True)

    directions = ('down', 'up', 'right')
    sheet = Image.new('RGBA', (CELL * 3, CELL * 3), (0, 0, 0, 0))

    for row, direction in enumerate(directions):
        for col, step in enumerate((0, 1, 2)):
            frame = draw_bomberman_frame(direction, step)
            sheet.paste(frame, (col * CELL, row * CELL))

    out_path = out_dir / 'bomberman_sheet.png'
    sheet.save(out_path)
    print(f'Сохранено: {out_path}')


if __name__ == '__main__':
    main()
