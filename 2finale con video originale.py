import json, os, re, shutil, subprocess, tempfile, requests
from datetime import datetime
from io import BytesIO
from bs4 import BeautifulSoup
from urllib.parse import urljoin
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

# ================= IMPOSTAZIONI PC =================
VIDEO_HQ_FILE = "video_originale.mp4"          # Il tuo video originale in alta risoluzione
JSON_FILE = "piano_montaggio.json"   # Scaricato da Colab
AUDIO_FILE = "audio_completo.mp3"    # Scaricato da Colab
FINAL_VIDEO = f"Video_Finale_HQ_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
# ===================================================

def trova_ffmpeg():
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    if os.path.exists("ffmpeg.exe"):
        return os.path.abspath("ffmpeg.exe")
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        pass
    raise FileNotFoundError("⚠️ FFmpeg non trovato! Esegui: py -3.14 -m pip install imageio-ffmpeg")

def rileva_codec_veloce(ffmpeg_exe):
    test = subprocess.run(
        [ffmpeg_exe, "-f", "lavfi", "-i", "color=c=black:s=64x64:d=0.1", "-c:v", "h264_qsv", "-f", "null", "-"],
        capture_output=True
    )
    if test.returncode == 0:
        print("⚡ Accelerazione hardware Intel Iris Xe (h264_qsv) ATTIVA!")
        return "qsv"
    print("💻 Uso codifica standard CPU (libx264).")
    return "cpu"

def get_video_info(ffmpeg_exe, vid_path):
    res = subprocess.run([ffmpeg_exe, "-i", vid_path], capture_output=True, text=True)
    m_res = re.search(r"Stream.*Video:.*?(\d{2,5})x(\d{2,5})", res.stderr)
    m_fps = re.search(r"(\d+(?:\.\d+)?)\s*fps", res.stderr)
    w = int(m_res.group(1)) if m_res else 1920
    h = int(m_res.group(2)) if m_res else 1080
    fps = m_fps.group(1) if m_fps else "30"
    return w, h, fps

def get_font_path():
    for f in [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc"
    ]:
        if os.path.exists(f):
            return f
    return ""

def to_ms(ts):
    parts = [float(p) for p in str(ts).strip().split(":")]
    if len(parts) == 2:
        return int(parts.pop(0) * 60000 + parts.pop(0) * 1000)
    return int(parts.pop(0) * 3600000 + parts.pop(0) * 60000 + parts.pop(0) * 1000)

def wrap_text_lines(draw, text, font, max_w):
    if draw.textbbox((0, 0), text, font=font)[2] <= max_w:
        return [text]
    tokens = text.split(" ") if " " in text else re.split(r"(?<=[/-])", text)
    lines, curr = [], ""
    for tok in tokens:
        sep = " " if (" " in text and curr) else ""
        test = curr + sep + tok
        if draw.textbbox((0, 0), test, font=font)[2] <= max_w:
            curr = test
        else:
            if curr:
                lines.append(curr)
            curr = tok
    if curr:
        lines.append(curr)
    return lines

def create_banner(url_text, w, h, out_png, font_path):
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    is_v, max_w = h > w, int(w * 0.86)
    f_size = int(w * 0.068) if is_v else int(h * 0.055)
    while f_size > 18:
        font = ImageFont.truetype(font_path, f_size) if font_path else ImageFont.load_default()
        lines = wrap_text_lines(draw, url_text, font, max_w)
        if all(draw.textbbox((0, 0), ln, font=font)[2] <= max_w for ln in lines) and len(lines) <= 3:
            break
        f_size -= 2
    lhs = [draw.textbbox((0, 0), ln, font=font)[3] - draw.textbbox((0, 0), ln, font=font)[1] for ln in lines]
    lws = [draw.textbbox((0, 0), ln, font=font)[2] - draw.textbbox((0, 0), ln, font=font)[0] for ln in lines]
    sp = int(f_size * 0.25)
    th, tw = sum(lhs) + sp * (len(lines) - 1), max(lws)
    px, py = int(f_size * 0.55), int(f_size * 0.35)
    bw, bh = tw + px * 2, th + py * 2
    bx, by = (w - bw) // 2, int(h * (0.76 if is_v else 0.82)) - (bh // 2)
    draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=14, fill=(15, 23, 42, 235), outline=(250, 204, 21, 255), width=3)
    cy = by + py
    for ln, lw, lh in zip(lines, lws, lhs):
        bb = draw.textbbox((0, 0), ln, font=font)
        draw.text(((w - lw) // 2 - bb[0], cy - bb[1]), ln, font=font, fill=(255, 255, 255, 255))
        cy += lh + sp
    img.save(out_png)

def crea_outro(w, h, out_img_path, font_path, is_it=True):
    bg = Image.new("RGB", (w, h), (15, 23, 42))
    try:
        soup = BeautifulSoup(requests.get("https://costycnc.it", timeout=6).text, "html.parser")
        for img in soup.find_all("img", src=True):
            src = urljoin("https://costycnc.it", img["src"])
            if any(k in src.lower() for k in ["foto/", "hobby", "mini", "media", "xbig", "costycnc"]):
                ir = requests.get(src, timeout=5)
                if ir.status_code == 200:
                    foto = Image.open(BytesIO(ir.content)).convert("RGB")
                    if foto.width >= 300 and foto.height >= 200:
                        ratio = max(w / foto.width, h / foto.height)
                        nw, nh = int(foto.width * ratio), int(foto.height * ratio)
                        foto = foto.resize((nw, nh), Image.Resampling.LANCZOS).crop(((nw - w) // 2, (nh - h) // 2, (nw + w) // 2, (nh + h) // 2))
                        bg = ImageEnhance.Brightness(foto).enhance(0.32)
                        break
    except Exception:
        pass
    draw = ImageDraw.Draw(bg)
    is_v, max_w = h > w, int(w * 0.84)
    m = int(min(w, h) * 0.04)
    draw.rectangle([m, m, w - m, h - m], outline=(250, 204, 21), width=6)
    def draw_cw(text, y_r, b_sz, col, box=None):
        fs = b_sz
        while fs > 16:
            font = ImageFont.truetype(font_path, fs) if font_path else ImageFont.load_default()
            lines = wrap_text_lines(draw, text, font, max_w)
            if all(draw.textbbox((0, 0), ln, font=font)[2] <= max_w for ln in lines):
                break
            fs -= 2
        lhs = [draw.textbbox((0, 0), ln, font=font)[3] - draw.textbbox((0, 0), ln, font=font)[1] for ln in lines]
        lws = [draw.textbbox((0, 0), ln, font=font)[2] - draw.textbbox((0, 0), ln, font=font)[0] for ln in lines]
        sp = int(fs * 0.25)
        th, tw = sum(lhs) + sp * (len(lines) - 1), max(lws)
        sy = int(h * y_r) - (th // 2)
        if box:
            px, py = int(fs * 0.6), int(fs * 0.4)
            bx = (w - (tw + px * 2)) // 2
            draw.rounded_rectangle([bx, sy - py, bx + tw + px * 2, sy + th + py], radius=14, fill=box)
        cy = sy
        for ln, lw, lh in zip(lines, lws, lhs):
            bb = draw.textbbox((0, 0), ln, font=font)
            draw.text(((w - lw) // 2 - bb[0], cy - bb[1]), ln, font=font, fill=col)
            cy += lh + sp
    sub_t = "Tutorial Creativi & Progetti Fai-da-Te" if is_it else "From Drawing to Hot-Wire Foam Cut in One Click"
    cta_t = "Iscriviti al Canale per Nuovi Video!" if is_it else "Try the Free Browser Tools & Subscribe!"
    draw_cw("COSTYCNC.IT", 0.32, int(w * 0.11 if is_v else h * 0.11), (250, 204, 21))
    draw_cw(sub_t, 0.50, int(w * 0.055 if is_v else h * 0.048), (255, 255, 255))
    draw_cw(cta_t, 0.70, int(w * 0.045 if is_v else h * 0.038), (15, 23, 42), box=(250, 204, 21))
    bg.save(out_img_path)

def monta_locale():
    for f in [VIDEO_HQ_FILE, JSON_FILE, AUDIO_FILE]:
        if not os.path.exists(f):
            print(f"⚠️ File mancante: '{f}'")
            return
    ffmpeg = trova_ffmpeg()
    mode = rileva_codec_veloce(ffmpeg)
    enc_hq = ["-c:v", "h264_qsv", "-global_quality", "20"] if mode == "qsv" else ["-c:v", "libx264", "-preset", "fast", "-crf", "18"]

    with open(JSON_FILE, "r", encoding="utf-8") as f:
        plan = json.load(f)

    font_path = get_font_path()
    clips = plan.get("keep_clips", [])
    hook_str = plan.get("hook", "")
    is_it = plan.get("is_it", True)
    outro_dur = float(plan.get("outro_dur_sec", 6.0))
    prev_lbl = "ANTEPRIMA RISULTATO FINALE" if is_it else "FINAL RESULT PREVIEW"

    with tempfile.TemporaryDirectory() as tmp:
        print("1/3 - Taglio e accelerazione clip in alta qualità sul PC...")
        seg_files, url_overlays, curr_new_ms = [], [], 0

        if hook_str and "-" in hook_str:
            hs, he = [to_ms(x) for x in hook_str.split("-")]
            if he > hs:
                hp = os.path.join(tmp, "hook.mp4")
                fp_esc = font_path.replace(":", "\\:")
                vf_h = f"drawtext=fontfile='{fp_esc}':text='{prev_lbl}':fontcolor=yellow:fontsize=h*0.045:box=1:boxcolor=black@0.75:boxborderw=14:x=(w-text_w)/2:y=40" if font_path else "null"
                subprocess.run([ffmpeg, "-y", "-ss", f"{hs/1000:.3f}", "-to", f"{he/1000:.3f}", "-i", VIDEO_HQ_FILE, "-vf", vf_h, *enc_hq, "-an", hp], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
                seg_files.append(hp)
                curr_new_ms += (he - hs)

        for i, c in enumerate(clips):
            s_ms, e_ms = to_ms(c["start"]), to_ms(c["end"])
            spd = float(c.get("speed", 1.0)) or 1.0
            if e_ms <= s_ms:
                continue
            if c.get("url", "").strip():
                url_overlays.append((curr_new_ms / 1000.0, (curr_new_ms + 3800) / 1000.0, c["url"].strip()))
            p = os.path.join(tmp, f"c_{i:02d}.mp4")
            vf = ["-vf", f"setpts=PTS/{spd:.2f}"] if spd != 1.0 else []
            subprocess.run([ffmpeg, "-y", "-ss", f"{s_ms/1000:.3f}", "-to", f"{e_ms/1000:.3f}", "-i", VIDEO_HQ_FILE, *vf, *enc_hq, "-an", p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
            seg_files.append(p)
            curr_new_ms += int((e_ms - s_ms) / spd)

        list_txt = os.path.join(tmp, "list.txt")
        with open(list_txt, "w") as f:
            for p in seg_files:
                f.write(f"file '{p}'\n")
        base_video = os.path.join(tmp, "base.mp4")
        subprocess.run([ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", list_txt, "-c", "copy", base_video], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        print("2/3 - Applicazione banner e schermata finale...")
        vw, vh, fps_s = get_video_info(ffmpeg, base_video)
        vid_merge = base_video
        if url_overlays:
            u_urls = list(set(u for _, _, u in url_overlays))
            u_map = {u: os.path.join(tmp, f"u_{i}.png") for i, u in enumerate(u_urls)}
            for u, png in u_map.items():
                create_banner(u, vw, vh, png, font_path)
            cmd = [ffmpeg, "-y", "-i", base_video] + [x for u in u_urls for x in ("-i", u_map[u])]
            f_parts, last_v = [], "[0:v]"
            for i, (st, en, u) in enumerate(url_overlays):
                ov = f"[v{i}]"
                f_parts.append(f"{last_v}[{u_urls.index(u)+1}:v]overlay=0:0:enable='between(t,{st:.2f},{en:.2f})'{ov}")
                last_v = ov
            vid_merge = os.path.join(tmp, "banners.mp4")
            subprocess.run(cmd + ["-filter_complex", ";".join(f_parts), "-map", last_v, *enc_hq, vid_merge], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        o_img, o_mp4 = os.path.join(tmp, "outro.jpg"), os.path.join(tmp, "outro.mp4")
        crea_outro(vw, vh, o_img, font_path, is_it=is_it)
        subprocess.run([ffmpeg, "-y", "-loop", "1", "-i", o_img, "-t", f"{outro_dur:.2f}", "-r", fps_s, *enc_hq, "-pix_fmt", "yuv420p", o_mp4], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        f_list = os.path.join(tmp, "final_list.txt")
        with open(f_list, "w") as f:
            f.write(f"file '{vid_merge}'\n")
            f.write(f"file '{o_mp4}'\n")
        full_vid = os.path.join(tmp, "full_vid.mp4")
        subprocess.run([ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", f_list, "-c", "copy", full_vid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        print("3/3 - Unione video HQ con traccia audio da Colab...")
        subprocess.run([ffmpeg, "-y", "-i", full_vid, "-i", AUDIO_FILE, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", FINAL_VIDEO], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    print(f"✅ Completato! Video finale pronto: '{FINAL_VIDEO}'")

if __name__ == "__main__":
    monta_locale()

