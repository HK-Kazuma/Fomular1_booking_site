"""文字の札の画像を描く小道具（フォントを探す・PNG のバイト列にする）。gp_gate・vip_suite の看板で使う。"""
import io

from PIL import ImageFont


def font(size, jp=False):
    names = (["C:/Windows/Fonts/meiryob.ttc", "C:/Windows/Fonts/YuGothB.ttc", "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"]
             if jp else ["C:/Windows/Fonts/arialbd.ttf", "DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"])
    for f in names:
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def png(im):
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()
