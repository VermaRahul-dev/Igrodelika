from PIL import Image, ImageDraw


def generate_topdown_worker(
    pushing: bool = False,
    size: int = 256,
    filename: str = "worker_idle.png",
) -> str:
    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    cx, cy = s / 2, s / 2

    # Единая палитра
    outline_col = (35, 38, 46, 255)
    shadow_col = (0, 0, 0, 45)
    vest_col = (245, 130, 32, 255)       # Оранжевая сигнальная жилетка
    vest_stripe = (255, 235, 130, 255)  # Светоотражающие полосы
    shirt_col = (55, 95, 155, 255)      # Синие рукава
    glove_col = (235, 238, 242, 255)    # Рабочие перчатки
    helmet_col = (255, 200, 35, 255)    # Желтая каска
    helmet_hi = (255, 228, 110, 255)    # Ребро жесткости каски
    visor_col = (230, 170, 20, 255)     # Козырек каски

    lw = int(7 * scale)

    # 1. Мягкая тень под персонажем
    draw.ellipse(
        [cx - 108 * scale, cy - 68 * scale, cx + 108 * scale, cy + 112 * scale],
        fill=shadow_col,
    )

    # 2. Руки и перчатки
    for side in (-1, 1):
        if pushing:
            # Вытянуты вперёд (толкаем ящик)
            arm_x = cx + side * 88 * scale
            draw.rounded_rectangle(
                [arm_x - 24 * scale, cy - 96 * scale, arm_x + 24 * scale, cy - 10 * scale],
                radius=22 * scale,
                fill=shirt_col,
                outline=outline_col,
                width=lw,
            )
            draw.ellipse(
                [arm_x - 23 * scale, cy - 118 * scale, arm_x + 23 * scale, cy - 72 * scale],
                fill=glove_col,
                outline=outline_col,
                width=lw,
            )
        else:
            # Спокойно вдоль корпуса (слегка выступают по бокам от жилета)
            arm_x = cx + side * 98 * scale
            draw.rounded_rectangle(
                [arm_x - 20 * scale, cy - 30 * scale, arm_x + 20 * scale, cy + 44 * scale],
                radius=18 * scale,
                fill=shirt_col,
                outline=outline_col,
                width=lw,
            )
            draw.ellipse(
                [arm_x - 18 * scale, cy - 48 * scale, arm_x + 18 * scale, cy - 12 * scale],
                fill=glove_col,
                outline=outline_col,
                width=lw,
            )

    # 3. Плечи и торс (сигнальный жилет)
    torso_box = [cx - 104 * scale, cy - 48 * scale, cx + 104 * scale, cy + 68 * scale]
    draw.rounded_rectangle(
        torso_box,
        radius=46 * scale,
        fill=vest_col,
        outline=outline_col,
        width=lw,
    )

    # Светоотражающие полосы на плечах
    for side in (-1, 1):
        sx = cx + side * 64 * scale
        draw.rectangle(
            [sx - 15 * scale, cy - 44 * scale, sx + 15 * scale, cy + 64 * scale],
            fill=vest_stripe,
        )

    # Повторный контур торса поверх полос
    draw.rounded_rectangle(
        torso_box,
        radius=46 * scale,
        outline=outline_col,
        width=lw,
    )

    # 4. Козырек каски (выступает вперёд — вверх)
    draw.pieslice(
        [cx - 56 * scale, cy - 102 * scale, cx + 56 * scale, cy + 8 * scale],
        start=200,
        end=340,
        fill=visor_col,
        outline=outline_col,
        width=lw,
    )

    # 5. Купол каски строго по центру вращения
    r_head = 62 * scale
    draw.ellipse(
        [cx - r_head, cy - r_head - 4 * scale, cx + r_head, cy + r_head - 4 * scale],
        fill=helmet_col,
        outline=outline_col,
        width=lw,
    )

    # Центральное ребро жесткости на макушке каски
    draw.rounded_rectangle(
        [cx - 14 * scale, cy - 56 * scale, cx + 14 * scale, cy + 44 * scale],
        radius=11 * scale,
        fill=helmet_hi,
        outline=outline_col,
        width=int(5 * scale),
    )

    final_img = img.resize((size, size), resample=Image.Resampling.LANCZOS)
    final_img.save(filename)
    return filename


if __name__ == "__main__":
    generate_topdown_worker(pushing=False, size=256, filename="worker_idle.png")
    generate_topdown_worker(pushing=True, size=256, filename="worker_push.png")