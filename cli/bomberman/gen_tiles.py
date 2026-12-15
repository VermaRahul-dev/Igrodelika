from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw

CELL = 64

def draw_grass(d: ImageDraw.ImageDraw, ox: int, oy: int) -> None:
    d.rectangle([ox, oy, ox + CELL - 1, oy + CELL - 1], fill=(58, 128, 72, 255))
    # Лёгкая текстура травинок
    tufts = [(12, 16), (44, 14), (26, 34), (14, 50), (48, 46), (34, 20)]
    for tx, ty in tufts:
        x, y = ox + tx, oy + ty
        d.line([(x, y), (x - 2, y - 5)], fill=(78, 158, 92, 255), width=2)
        d.line([(x + 2, y), (x + 4, y - 4)], fill=(44, 102, 56, 255), width=2)

def draw_stone(d: ImageDraw.ImageDraw, ox: int, oy: int) -> None:
    # Нерушимая каменная колонна со скошенными гранями (3D-фаска)
    d.rectangle([ox, oy, ox + CELL - 1, oy + CELL - 1], fill=(92, 100, 116, 255))
    # Верхний и левый блик
    d.polygon([(ox, oy), (ox + CELL - 1, oy), (ox + CELL - 9, oy + 8), (ox + 8, oy + 8)], fill=(142, 152, 172, 255))
    d.polygon([(ox, oy), (ox + 8, oy + 8), (ox + 8, oy + CELL - 9), (ox, oy + CELL - 1)], fill=(124, 134, 154, 255))
    # Нижняя и правая тень
    d.polygon([(ox, oy + CELL - 1), (ox + 8, oy + CELL - 9), (ox + CELL - 9, oy + CELL - 9), (ox + CELL - 1, oy + CELL - 1)], fill=(48, 54, 66, 255))
    d.polygon([(ox + CELL - 1, oy), (ox + CELL - 1, oy + CELL - 1), (ox + CELL - 9, oy + CELL - 9), (ox + CELL - 9, oy + 8)], fill=(60, 66, 80, 255))
    # Внутренний контур
    d.rectangle([ox + 8, oy + 8, ox + CELL - 9, oy + CELL - 9], outline=(42, 46, 56, 255), width=1)

def draw_brick(d: ImageDraw.ImageDraw, ox: int, oy: int) -> None:
    # Разрушаемая кирпичная кладка
    mortar = (68, 56, 52, 255)
    brick_main = (186, 86, 54, 255)
    brick_hi = (214, 112, 76, 255)
    d.rectangle([ox, oy, ox + CELL - 1, oy + CELL - 1], fill=mortar)

    rows = 4
    rh = CELL // rows
    for r in range(rows):
        y0 = oy + r * rh + 2
        y1 = oy + (r + 1) * rh - 2
        shift = (CELL // 4) if (r % 2 == 1) else 0
        for c in range(-1, 3):
            x0 = max(ox + 1, ox + c * (CELL // 2) + shift + 2)
            x1 = min(ox + CELL - 2, ox + (c + 1) * (CELL // 2) + shift - 2)
            if x1 > x0 + 3:
                d.rectangle([x0, y0, x1, y1], fill=brick_main)
                d.line([(x0, y0), (x1, y0)], fill=brick_hi, width=2)

def draw_door(d: ImageDraw.ImageDraw, ox: int, oy: int, opened: bool) -> None:
    # Арка двери поверх пола
    d.rounded_rectangle([ox + 10, oy + 6, ox + 54, oy + 58], radius=10, fill=(52, 58, 72, 255), outline=(22, 24, 32, 255), width=2)
    if opened:
        # Светящийся изумрудный портал выхода
        d.rounded_rectangle([ox + 15, oy + 11, ox + 49, oy + 55], radius=7, fill=(46, 215, 130, 255))
        d.rounded_rectangle([ox + 21, oy + 17, ox + 43, oy + 52], radius=5, fill=(145, 255, 195, 255))
    else:
        # Деревянная створка с решёткой
        d.rounded_rectangle([ox + 15, oy + 11, ox + 49, oy + 55], radius=7, fill=(128, 78, 44, 255), outline=(36, 24, 18, 255), width=2)
        d.line([(ox + 32, oy + 12), (ox + 32, oy + 54)], fill=(64, 40, 24, 255), width=2)
        d.ellipse([ox + 36, oy + 31, ox + 42, oy + 37], fill=(235, 195, 65, 255))

def draw_powerup(d: ImageDraw.ImageDraw, ox: int, oy: int, kind: str) -> None:
    # Плитка бонуса с золотой рамкой
    bg = (44, 92, 178, 255) if kind == 'bomb' else (188, 68, 38, 255)
    d.rounded_rectangle([ox + 8, oy + 8, ox + 56, oy + 56], radius=10, fill=bg, outline=(250, 212, 68, 255), width=3)
    cx, cy = ox + 32, oy + 33
    if kind == 'bomb':
        d.ellipse([cx - 11, cy - 9, cx + 11, cy + 13], fill=(28, 30, 38, 255), outline=(240, 244, 255, 255), width=2)
        d.line([(cx + 3, cy - 10), (cx + 9, cy - 16)], fill=(255, 224, 82, 255), width=3)
    else:
        # Значок пламени (+1 радиус)
        d.polygon([(cx, cy - 15), (cx + 12, cy + 3), (cx + 6, cy + 14), (cx - 6, cy + 14), (cx - 12, cy + 3)], fill=(255, 215, 64, 255))
        d.polygon([(cx, cy - 6), (cx + 6, cy + 5), (cx, cy + 12), (cx - 6, cy + 5)], fill=(255, 250, 210, 255))

def draw_flame(d: ImageDraw.ImageDraw, ox: int, oy: int, phase: int) -> None:
    # 2 кадра огня взрыва
    cx, cy = ox + 32, oy + 32
    r_out = 26 if phase == 0 else 22
    r_in = 15 if phase == 0 else 18
    d.ellipse([cx - r_out, cy - r_out, cx + r_out, cy + r_out], fill=(255, 96, 24, 235))
    d.ellipse([cx - r_in, cy - r_in, cx + r_in, cy + r_in], fill=(255, 226, 72, 250))

def draw_enemy(d: ImageDraw.ImageDraw, ox: int, oy: int, step: int) -> None:
    # Классический аркадный враг-шарик (Ballom)
    cx, cy = ox + 32, oy + 33 + (-2 if step == 1 else 0)
    d.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], fill=(235, 98, 48, 255), outline=(24, 20, 28, 255), width=2)
    # Глаза и улыбка
    d.ellipse([cx - 10, cy - 8, cx - 3, cy + 1], fill=(255, 255, 255, 255))
    d.ellipse([cx + 3, cy - 8, cx + 10, cy + 1], fill=(255, 255, 255, 255))
    d.ellipse([cx - 7, cy - 5, cx - 4, cy - 1], fill=(20, 22, 30, 255))
    d.ellipse([cx + 4, cy - 5, cx + 7, cy - 1], fill=(20, 22, 30, 255))
    d.arc([cx - 9, cy + 1, cx + 9, cy + 11], start=10, end=170, fill=(24, 20, 28, 255), width=2)

def main() -> None:
    base_dir = Path(__file__).resolve().parent / 'assets' / 'textures'
    base_dir.mkdir(parents=True, exist_ok=True)

    tiles = [
        ('bm_grass',       lambda d, x, y: draw_grass(d, x, y)),
        ('bm_stone',       lambda d, x, y: draw_stone(d, x, y)),
        ('bm_brick',       lambda d, x, y: draw_brick(d, x, y)),
        ('bm_door_open',   lambda d, x, y: draw_door(d, x, y, True)),
        ('bm_door_closed', lambda d, x, y: draw_door(d, x, y, False)),
        ('bm_bonus_bomb',  lambda d, x, y: draw_powerup(d, x, y, 'bomb')),
        ('bm_bonus_fire',  lambda d, x, y: draw_powerup(d, x, y, 'fire')),
        ('bm_flame_0',     lambda d, x, y: draw_flame(d, x, y, 0)),
        ('bm_flame_1',     lambda d, x, y: draw_flame(d, x, y, 1)),
        ('bm_enemy_0',     lambda d, x, y: draw_enemy(d, x, y, 0)),
        ('bm_enemy_1',     lambda d, x, y: draw_enemy(d, x, y, 1)),
    ]

    sheet = Image.new('RGBA', (CELL * len(tiles), CELL), (0, 0, 0, 0))
    draw = ImageDraw.Draw(sheet)

    regions_lines = [
        'texture:',
        '  name: bomberman_tiles',
        '  source: bomberman_tiles.png',
        '  origin: top_left',
        f'  frame_size: [{CELL}, {CELL}]',
        '  regions:',
    ]

    for idx, (name, fn) in enumerate(tiles):
        ox = idx * CELL
        fn(draw, ox, 0)
        regions_lines.append(f'    {name}: {{ x: {ox}, y: 0 }}')

    png_path = base_dir / 'bomberman_tiles.png'
    atlas_path = base_dir / 'bomberman_tiles.atlas'

    sheet.save(png_path)
    atlas_path.write_text('\n'.join(regions_lines) + '\n', encoding='utf-8')
    print(f'Сохранено: {png_path} и {atlas_path}')

if __name__ == '__main__':
    main()
