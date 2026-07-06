from PIL import Image, ImageDraw, ImageFont
import os

def create_texture(filename, color, noise_color, size=(64, 64), noise_density=0.1):
    img = Image.new('RGB', size, color)
    draw = ImageDraw.Draw(img)
    import random
    for _ in range(int(size[0] * size[1] * noise_density)):
        x = random.randint(0, size[0]-1)
        y = random.randint(0, size[1]-1)
        draw.point((x, y), fill=noise_color)
    img.save(filename)

def create_button(filename, base_color, border_color, text_color, size=(200, 40)):
    img = Image.new('RGB', size, base_color)
    draw = ImageDraw.Draw(img)
    # Border
    draw.rectangle([0, 0, size[0]-1, size[1]-1], outline=border_color, width=2)
    # Inner noise
    import random
    for _ in range(200):
        x = random.randint(2, size[0]-3)
        y = random.randint(2, size[1]-3)
        draw.point((x, y), fill=border_color)
    img.save(filename)

if __name__ == "__main__":
    # 1. Dirt Background (Dark Brown with lighter specks)
    create_texture("bg_dirt.png", (46, 30, 19), (69, 45, 28), size=(100, 100), noise_density=0.3)
    
    # 2. Stone UI Background (Grey)
    create_texture("bg_stone.png", (198, 198, 198), (255, 255, 255), size=(100, 100), noise_density=0.05)

    # 3. Button Normal (MC Stone Button style)
    create_button("btn_normal.png", (128, 128, 128), (0, 0, 0), (255, 255, 255))
    
    # 4. Button Hover (Lighter)
    create_button("btn_hover.png", (160, 160, 255), (0, 0, 0), (255, 255, 255))

    # 5. Progress Bar Background (Black)
    img = Image.new('RGB', (300, 20), (0, 0, 0))
    img.save("progress_bg.png")
    
    # 6. Progress Bar Fill (Green)
    img = Image.new('RGB', (300, 20), (0, 255, 0))
    img.save("progress_fill.png")
