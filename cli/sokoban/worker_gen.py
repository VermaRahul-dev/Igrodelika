from pathlib import Path
from PIL import Image, ImageDraw


def draw_worker_frame(
    size: int = 256,
    *,
    left_foot: float = 0.0,
    right_foot: float = 0.0,
    left_arm: float = 0.0,
    right_arm: float = 0.0,
    torso_bob: float = 0.0,
    torso_lean: float = 0.0,
) -> Image.Image:
    """
    Отрисовка одного кадра рабочего (вид сверху, лицо направлено ВВЕРХ).
    Параметры сдвига заданы в базовых единицах (при size=256).
    """
    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    cx = s / 2
    cy = s / 2 + torso_bob * scale

    # Единая палитра
    outline_col = (35, 38, 46, 255)
    shadow_col = (0, 0, 0, 45)
    pants_col = (44, 68, 108, 255)       # Тёмно-синие штанины
    boot_col = (68, 45, 32, 255)         # Рабочие ботинки
    boot_tip = (92, 62, 44, 255)         # Носок ботинка
    vest_col = (245, 130, 32, 255)       # Оранжевая жилетка
    vest_stripe = (255, 235, 130, 255)  # Светоотражающие полосы
    shirt_col = (55, 95, 155, 255)      # Синие рукава
    glove_col = (235, 238, 242, 255)    # Белые/серые перчатки
    helmet_col = (255, 200, 35, 255)    # Жёлтая каска
    helmet_hi = (255, 228, 110, 255)    # Ребро жёсткости
    visor_col = (230, 170, 20, 255)     # Козырёк

    lw = int(7 * scale)

    # 1. Тень под персонажем
    draw.ellipse(
        [cx - 104 * scale, cy - 64 * scale, cx + 104 * scale, cy + 108 * scale],
        fill=shadow_col,
    )

    # 2. Ноги и ботинки (рисуются ПОД торсом; выступают при шаге)
    for side, foot_offset in ((-1, left_foot), (1, right_foot)):
        if abs(foot_offset) < 0.5:
            continue
        fx = cx + side * 46 * scale
        # foot_offset > 0 — шаг вперёд (вверх), < 0 — шаг назад (вниз)
        fy = cy - foot_offset * scale

        # Штанина
        leg_top = min(cy, fy)
        leg_bot = max(cy, fy)
        draw.rounded_rectangle(
            [fx - 20 * scale, leg_top - 12 * scale, fx + 20 * scale, leg_bot + 12 * scale],
            radius=16 * scale,
            fill=pants_col,
            outline=outline_col,
            width=int(6 * scale),
        )

        # Ботинок (выступает из-под жилетки)
        boot_y1 = fy - 24 * scale if foot_offset > 0 else fy - 14 * scale
        boot_y2 = fy + 16 * scale if foot_offset > 0 else fy + 26 * scale
        draw.rounded_rectangle(
            [fx - 22 * scale, boot_y1, fx + 22 * scale, boot_y2],
            radius=16 * scale,
            fill=boot_col,
            outline=outline_col,
            width=lw,
        )
        # Светлый носок ботинка спереди
        if foot_offset > 0:
            draw.chord(
                [fx - 17 * scale, boot_y1 + 4 * scale, fx + 17 * scale, boot_y1 + 26 * scale],
                start=180,
                end=360,
                fill=boot_tip,
            )

    # 3. Руки и перчатки
    # Базовое положение в idle — слегка согнуты по бокам; при толкании вытягиваются к краю (cy - 122)
    for side, arm_ext in ((-1, left_arm), (1, right_arm)):
        arm_x = cx + side * (86 - arm_ext * 0.12) * scale
        hand_y = cy - (32 + arm_ext) * scale
        shoulder_y = cy + 12 * scale

        # Рукав
        draw.rounded_rectangle(
            [arm_x - 23 * scale, hand_y + 10 * scale, arm_x + 23 * scale, shoulder_y],
            radius=21 * scale,
            fill=shirt_col,
            outline=outline_col,
            width=lw,
        )
        # Перчатка
        draw.ellipse(
            [arm_x - 22 * scale, hand_y - 16 * scale, arm_x + 22 * scale, hand_y + 28 * scale],
            fill=glove_col,
            outline=outline_col,
            width=lw,
        )

    # 4. Торс и сигнальная жилетка
    torso_y = cy - torso_lean * scale
    torso_box = [
        cx - 102 * scale,
        torso_y - 46 * scale,
        cx + 102 * scale,
        torso_y + 66 * scale,
    ]
    draw.rounded_rectangle(
        torso_box,
        radius=45 * scale,
        fill=vest_col,
        outline=outline_col,
        width=lw,
    )

    # Светоотражающие полосы
    for side in (-1, 1):
        sx = cx + side * 62 * scale
        draw.rectangle(
            [sx - 14 * scale, torso_y - 42 * scale, sx + 14 * scale, torso_y + 62 * scale],
            fill=vest_stripe,
        )

    # Контур жилетки поверх полос
    draw.rounded_rectangle(
        torso_box,
        radius=45 * scale,
        outline=outline_col,
        width=lw,
    )

    # 5. Козырёк каски (смотрит строго вверх — направление взгляда/движения)
    head_y = torso_y - torso_lean * 0.5 * scale
    draw.pieslice(
        [cx - 56 * scale, head_y - 100 * scale, cx + 56 * scale, head_y + 10 * scale],
        start=200,
        end=340,
        fill=visor_col,
        outline=outline_col,
        width=lw,
    )

    # 6. Купол каски
    r_head = 60 * scale
    draw.ellipse(
        [cx - r_head, head_y - r_head - 4 * scale, cx + r_head, head_y + r_head - 4 * scale],
        fill=helmet_col,
        outline=outline_col,
        width=lw,
    )

    # Ребро жёсткости на каске
    draw.rounded_rectangle(
        [cx - 13 * scale, head_y - 54 * scale, cx + 13 * scale, head_y + 42 * scale],
        radius=10 * scale,
        fill=helmet_hi,
        outline=outline_col,
        width=int(5 * scale),
    )

    return img.resize((size, size), resample=Image.Resampling.LANCZOS)


def generate_worker_sprites(out_dir: str = "sprites", size: int = 256) -> None:
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    frames: dict[str, Image.Image] = {
        # Покой: руки аккуратно по бокам, ноги спрятаны под корпусом
        "worker_idle": draw_worker_frame(
            size,
            left_foot=0,
            right_foot=0,
            left_arm=6,
            right_arm=6,
        ),
        # Ходьба (4-кадровый цикл: левый шаг -> центр -> правый шаг -> центр)
        "worker_walk_0": draw_worker_frame(
            size,
            left_foot=68,
            right_foot=-56,
            left_arm=-8,
            right_arm=26,
            torso_bob=-3,
        ),
        "worker_walk_1": draw_worker_frame(
            size,
            left_foot=18,
            right_foot=-14,
            left_arm=4,
            right_arm=10,
            torso_bob=2,
        ),
        "worker_walk_2": draw_worker_frame(
            size,
            left_foot=-56,
            right_foot=68,
            left_arm=26,
            right_arm=-8,
            torso_bob=-3,
        ),
        "worker_walk_3": draw_worker_frame(
            size,
            left_foot=-14,
            right_foot=18,
            left_arm=10,
            right_arm=4,
            torso_bob=2,
        ),
        # Толкание ящика (2 кадра: упор руками в край клетки + переступание ногами)
        "worker_push_0": draw_worker_frame(
            size,
            left_foot=-48,
            right_foot=38,
            left_arm=76,
            right_arm=76,
            torso_lean=8,
        ),
        "worker_push_1": draw_worker_frame(
            size,
            left_foot=38,
            right_foot=-48,
            left_arm=76,
            right_arm=76,
            torso_lean=8,
        ),
    }

    for name, img in frames.items():
        img.save(out_path / f"{name}.png")

    # Превью-лист со всеми кадрами в ряд
    sheet = Image.new("RGBA", (size * len(frames), size), (30, 34, 42, 255))
    for i, img in enumerate(frames.values()):
        sheet.alpha_composite(img, (i * size, 0))
    sheet.save(out_path / "worker_sheet_preview.png")

    print(f"Сохранено {len(frames)} спрайтов и превью в папку '{out_path.resolve()}'.")


if __name__ == "__main__":
    generate_worker_sprites("sprites", size=256)
