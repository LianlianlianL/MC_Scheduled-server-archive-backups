from PIL import Image, ImageDraw

def create_minecraft_icon():
    # Create a 64x64 image (Grass block style)
    size = (64, 64)
    img = Image.new('RGB', size, color=(117, 70, 36)) # Dirt brown
    draw = ImageDraw.Draw(img)
    
    # Draw Grass top
    draw.rectangle([0, 0, 64, 20], fill=(76, 129, 29)) # Green
    
    # Add some "pixels" for texture
    import random
    for _ in range(50):
        x = random.randint(0, 63)
        y = random.randint(0, 63)
        if y < 20:
            color = (56, 109, 9) # Darker green
        else:
            color = (97, 50, 16) # Darker brown
        draw.point((x, y), fill=color)

    # Save as valid ICO
    img.save('mc_icon.ico', format='ICO', sizes=[(64, 64), (32, 32), (16, 16)])
    print("Icon created successfully.")

if __name__ == "__main__":
    create_minecraft_icon()
