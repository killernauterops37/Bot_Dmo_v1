"""Offline benchmark using synthetic document text only; no desktop capture."""
from statistics import median
import subprocess
import sys
from time import perf_counter
from PIL import Image, ImageDraw, ImageFont
from leer_nombres import leer


def main():
    image = Image.new('RGB', (640, 240), 'white')
    font = ImageFont.truetype('arial.ttf', 24)
    draw = ImageDraw.Draw(image)
    expected = 'DOCUMENT TEST 123'
    draw.text((20, 25), expected, fill='black', font=font)
    draw.text((20, 70), 'Local OCR sample', fill='black', font=font)
    times=[]
    correct=0
    for _ in range(10):
        start=perf_counter()
        result=leer(image, escala=1)
        times.append((perf_counter()-start)*1000)
        correct+=expected.casefold() in result.casefold()
    print(f'Synthetic document: {image.width}x{image.height}')
    print(f'Samples: {len(times)} | matches: {correct}')
    print(f'Median: {median(times):.1f} ms | min: {min(times):.1f} ms | max: {max(times):.1f} ms')


if __name__ == '__main__':
    if '--worker' in sys.argv:
        main()
    else:
        try:
            subprocess.run([sys.executable, __file__, '--worker'], timeout=15, check=True)
        except subprocess.TimeoutExpired:
            print('OCR timed out after 15 seconds; no valid latency result.')
            sys.exit(2)
