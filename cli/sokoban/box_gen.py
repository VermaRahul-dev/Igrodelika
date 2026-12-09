from pathlib import Path
from PIL import Image, ImageDraw


def draw_crate(
    size: int = 256,
    *,
    is_target: bool = False,
) -> Image.Image:
    """
    Генерирует ящик строго на весь размер холста (без прозрачных полей).
    is_target=False -> обычный деревянный ящик (box / crate)
    is_target=True  -> ящик на цели (box_target / crate_ok)
    """
    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    if not is_target:
        # Обычный ящик (тёплое дерево / оранжево-коричневый)
        outline = (42, 32, 26, 255)
        frame_main = (196, 126, 58, 255)
        frame_hi = (224, 154, 82, 255)
        frame_sh = (152, 92, 40, 255)
        inner_bg = (168, 104, 46, 255)
        plank_col = (184, 118, 54, 255)
        nail_col = (68, 56, 48, 255)
    else:
        # Ящик на цели (изумрудно-зелёный)
        outline = (24, 48, 34, 255)
        frame_main = (56, 168, 92, 255)
        frame_hi = (92, 204, 126, 255)
        frame_sh = (38, 128, 68, 255)
        inner_bg = (46, 144, 78, 255)
        plank_col = (64, 180, 102, 255)
        nail_col = (30, 62, 42, 255)

    lw = int(8 * scale)
    border = int(34 * scale)

    # 1. Внешний корпус строго от 0 до s (без прозрачных отступов!)
    draw.rectangle([0, 0, s - 1, s - 1], fill=frame_main)

    # Блики и тени по краям внешней рамки (объём)
    draw.polygon([(0, 0), (s, 0), (s - border, border), (border, border)], fill=frame_hi)
    draw.polygon([(0, 0), (border, border), (border, s - border), (0, s)], fill=frame_hi)
    draw.polygon([(0, s), (border, s - border), (s - border, s - border), (s, s)], fill=frame_sh)
    draw.polygon([(s, 0), (s, s), (s - border, s - border), (s - border, border)], fill=frame_sh)

    # 2. Внутренняя углублённая часть
    inner_box = [border, border, s - border, s - border]
    draw.rectangle(inner_box, fill=inner_bg, outline=outline, width=int(6 * scale))

    # 3. Диагональная распорка (крест-накрест или одна перекладина)
    diag_w = int(26 * scale)
    draw.line(
        [(border, border), (s - border, s - border)],
        fill=plank_col,
        width=diag_w,
    )
    draw.line(
        [(border, border), (s - border, s - border)],
        fill=outline,
        width=int(5 * scale),
    )

    # Перерисовка рамки поверх диагонали, чтобы стык был чистым
    draw.rectangle([0, 0, s - 1, border], fill=frame_hi)
    draw.rectangle([0, s - border, s - 1, s - 1], fill=frame_sh)
    draw.rectangle([0, border, border, s - border], fill=frame_main)
    draw.rectangle([s - border, border, s - 1, s - border], fill=frame_main)

    # Внутренний и внешний контур
    draw.rectangle(inner_box, outline=outline, width=int(6 * scale))
    draw.rectangle([lw // 2, lw // 2, s - 1 - lw // 2, s - 1 - lw // 2], outline=outline, width=lw)

    # 4. Заклёпки / гвозди по углам рамки
    r_nail = int(6 * scale)
    offset = border // 2
    for nx in (offset, s - offset):
        for ny in (offset, s - offset):
            draw.ellipse(
                [nx - r_nail, ny - r_nail, nx + r_nail, ny + r_nail],
                fill=nail_col,
            )

    return img.resize((size, size), resample=Image.Resampling.LANCZOS)


def generate_crates(out_dir: str = "sprites", size: int = 256) -> None:
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    # Сохраняем под самыми популярными именами, чтобы подхватилось сразу
    crate_normal = draw_crate(size, is_target=False)
    crate_target = draw_crate(size, is_target=True)

    for name in ("box", "crate", "icon_2"):
        crate_normal.save(out_path / f"{name}.png")

    for name in ("box_target", "box_ok", "crate_target", "icon_3"):
        crate_target.save(out_path / f"{name}.png")

    print(f"Спрайты ящиков (256x256, без отступов) сохранены в '{out_path.resolve()}'.")


if __name__ == "__main__":
    generate_crates("sprites", size=256)
