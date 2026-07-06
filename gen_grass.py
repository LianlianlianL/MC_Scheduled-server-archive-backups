from PIL import Image, ImageDraw

def create_grass_block_icon(filename, size=(32, 32)):
    img = Image.new('RGBA', size, (0, 0, 0, 0)) # Transparent BG
    draw = ImageDraw.Draw(img)
    
    # Dirt Body
    draw.rectangle([0, size[1]//3, size[0], size[1]], fill=(117, 70, 36))
    
    # Grass Top (with overhang)
    draw.rectangle([0, 0, size[0], size[1]//3], fill=(76, 129, 29))
    
    # Grass overhang pixels
    import random
    for i in range(0, size[0], 4):
        h = random.randint(2, 6)
        draw.rectangle([i, size[1]//3, i+3, size[1]//3 + h], fill=(76, 129, 29))
        
    img.save(filename)

if __name__ == "__main__":
    create_grass_block_icon("icon_grass.png")
