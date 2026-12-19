# ------------------
# 自作アイコン生成（Pillow）
# ------------------
"""Mabu Uninstaller のアイコンを描いて PNG / ICO を書き出す。"""

from __future__ import annotations

import os

from PIL import Image, ImageDraw

SIZE = 1024


def _gradient(size: int) -> Image.Image:
    top = (18, 58, 109)      # 紺
    bottom = (14, 154, 167)  # 青緑
    image = Image.new("RGB", (size, size))
    draw = ImageDraw.Draw(image)
    for y in range(size):
        ratio = y / max(1, size - 1)
        color = tuple(
            int(top[i] + (bottom[i] - top[i]) * ratio) for i in range(3)
        )
        draw.line([(0, y), (size, y)], fill=color)
    return image


def draw_icon(size: int = SIZE) -> Image.Image:
    scale = size / SIZE
    def s(value: float) -> float:
        return value * scale

    base = _gradient(size).convert("RGBA")
    mask = Image.new("L", (size, size), 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.rounded_rectangle(
        [s(24), s(24), s(1000), s(1000)], radius=s(210), fill=255
    )
    icon = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    icon.paste(base, (0, 0), mask)

    # うっすらした光の円（合成してから角丸で切り抜く）
    highlight = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    highlight_draw = ImageDraw.Draw(highlight)
    highlight_draw.ellipse(
        [s(560), s(-260), s(1240), s(420)],
        fill=(255, 255, 255, 36),
    )
    highlight.putalpha(
        Image.composite(
            highlight.getchannel("A"),
            Image.new("L", (size, size), 0),
            mask,
        )
    )
    icon.alpha_composite(highlight)
    draw = ImageDraw.Draw(icon)

    white = (255, 255, 255, 255)
    teal = (13, 116, 133, 255)
    orange = (255, 140, 40, 255)

    # ゴミ箱の取っ手と蓋
    draw.rounded_rectangle(
        [s(420), s(196), s(604), s(272)], radius=s(34), fill=white
    )
    draw.rounded_rectangle(
        [s(250), s(282), s(774), s(368)], radius=s(42), fill=white
    )

    # ゴミ箱の本体（台形）
    draw.polygon(
        [
            (s(302), s(404)),
            (s(722), s(404)),
            (s(676), s(842)),
            (s(348), s(842)),
        ],
        fill=white,
    )
    # 本体の縦スリット
    for x in (408, 490, 572):
        draw.rounded_rectangle(
            [s(x), s(470), s(x + 44), s(768)], radius=s(22), fill=teal
        )

    # 右下のチェックバッジ（きれいに消えた印）
    draw.ellipse(
        [s(618), s(618), s(908), s(908)], fill=orange
    )
    draw.ellipse(
        [s(618), s(618), s(908), s(908)],
        outline=white,
        width=max(1, int(s(26))),
    )
    draw.line(
        [(s(690), s(762)), (s(748), s(820)), (s(844), s(700))],
        fill=white,
        width=max(1, int(s(52))),
        joint="curve",
    )

    # きらめき
    for cx, cy, r in ((214, 214, 42), (812, 300, 30)):
        draw.polygon(
            [
                (s(cx), s(cy - r)),
                (s(cx + r * 0.32), s(cy - r * 0.32)),
                (s(cx + r), s(cy)),
                (s(cx + r * 0.32), s(cy + r * 0.32)),
                (s(cx), s(cy + r)),
                (s(cx - r * 0.32), s(cy + r * 0.32)),
                (s(cx - r), s(cy)),
                (s(cx - r * 0.32), s(cy - r * 0.32)),
            ],
            fill=(255, 255, 255, 220),
        )
    return icon


def main() -> None:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assets = os.path.join(root, "assets")
    os.makedirs(assets, exist_ok=True)
    icon = draw_icon()
    png_path = os.path.join(assets, "mabu-uninstaller.png")
    ico_path = os.path.join(assets, "mabu-uninstaller.ico")
    icon.save(png_path)
    icon.save(
        ico_path,
        format="ICO",
        sizes=[
            (16, 16),
            (24, 24),
            (32, 32),
            (48, 48),
            (64, 64),
            (128, 128),
            (256, 256),
        ],
    )
    print(f"wrote {png_path}")
    print(f"wrote {ico_path}")


if __name__ == "__main__":
    main()
