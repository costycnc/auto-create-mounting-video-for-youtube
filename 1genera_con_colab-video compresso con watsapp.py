# Su Google Colab esegui prima:
!pip install -q google-genai pydantic piper-tts pydub beautifulsoup4 requests
!apt-get -qq install -y ffmpeg

import warnings
warnings.filterwarnings("ignore", category=SyntaxWarning)

import json, os, re, time, wave, subprocess, tempfile, requests
from typing import List, Optional
from pydantic import BaseModel, Field
from bs4 import BeautifulSoup
from urllib.parse import urljoin
from pydub import AudioSegment
from piper.voice import PiperVoice
from piper.config import SynthesisConfig
from google import genai
from google.genai import types
from google.colab import files, userdata

# ================= IMPOSTAZIONI COLAB =================
VIDEO_LOW_FILE = "video_low_watsapp.mp4"   # Il video leggero caricato su Colab
PROMPT_FILE = "prompt.txt"
MUSIC_FILE = "music.mp3"           # Opzionale
PIPER_VOICE = "it_IT-paola-medium" # "it_IT-paola-medium", "it_IT-riccardo-x_low", "en_US-ryan-medium"

JSON_OUT = "piano_montaggio.json"
AUDIO_OUT = "audio_completo.mp3"
SRT_OUT = "subtitles.srt"
DESC_OUT = "descrizione_youtube.txt"
# ======================================================

class ClipItem(BaseModel):
    start: str = Field(description="Inizio clip MM:SS.ms")
    end: str = Field(description="Fine clip MM:SS.ms")
    speed: float = Field(default=1.0, description="Velocità: 1.0 normale")
    narration: str = Field(description="Narrazione sincronizzata alla durata EFFETTIVA della clip")
    url: Optional[str] = Field(default="", description="Eventuale URL breve a schermo")

class VideoPlan(BaseModel):
    hook: str = Field(default="", description="Intervallo anteprima finale es. 01:10-01:14")
    hook_narration: str = Field(default="", description="Frase breve per anteprima iniziale")
    keep_clips: List[ClipItem]
    outro_narration: str = Field(description="Frase finale per la schermata conclusiva")
    titles: List[str] = Field(description="3 titoli YouTube SEO")
    description: str = Field(description="Descrizione YouTube SEO completa")

def to_ms(ts):
    parts = [float(p) for p in str(ts).strip().split(":")]
    return int((parts[0] * 60 + parts[1]) * 1000) if len(parts) == 2 else int((parts[0] * 3600 + parts[1] * 60 + parts[2]) * 1000)

def ms_to_srt(ms):
    ms = max(0, int(ms))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, milli = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{milli:03d}"

def prepara_modello_piper(voice_name):
    clean_name = voice_name.replace(".onnx", "")
    onnx_file, json_file = f"{clean_name}.onnx", f"{clean_name}.onnx.json"
    if os.path.exists(onnx_file) and os.path.exists(json_file):
        return onnx_file
    print(f"   🌐 Scarico modello vocale '{onnx_file}'...")
    host = "huggingface" + ".co"
    repo = "/".join(["rhasspy", "piper-voices", "resolve", "main"])
    percorsi = {
        "it_IT-paola-medium": "it/it_IT/paola/medium/it_IT-paola-medium",
        "it_IT-riccardo-x_low": "it/it_IT/riccardo/x_low/it_IT-riccardo-x_low",
        "en_US-ryan-medium": "en/en_US/ryan/medium/en_US-ryan-medium",
    }
    sub = percorsi.get(clean_name, "it/it_IT/paola/medium/it_IT-paola-medium")
    for ext, dest in [(".onnx", onnx_file), (".onnx.json", json_file)]:
        r = requests.get(f"https://{host}/{repo}/{sub}{ext}", timeout=30)
        r.raise_for_status()
        with open(dest, "wb") as f:
            f.write(r.content)
    return onnx_file

def genera_voce(voce_piper, syn_cfg, testo, out_wav):
    with wave.open(out_wav, "wb") as wav_file:
        voce_piper.synthesize_wav(testo, wav_file, syn_config=syn_cfg)

def genera_musica_sottofondo(durata_ms, out_wav):
    dur_s = max(5.0, (durata_ms / 1000.0) + 1.0)
    expr = "0.18*sin(2*PI*130.81*t)+0.14*sin(2*PI*196.00*t)+0.12*sin(2*PI*246.94*t)*(0.6+0.4*sin(2*PI*0.18*t))+0.10*sin(2*PI*329.63*t)*(0.5+0.5*cos(2*PI*0.12*t))"
    af = f"lowpass=f=2200,aecho=0.8:0.88:60:0.4,volume=-5dB,afade=t=in:ss=0:d=1.5,afade=t=out:st={max(0.5, dur_s - 2.5):.2f}:d=2.5"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"aevalsrc='{expr}':s=44100:d={dur_s:.2f}", "-af", af, out_wav], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

def trova_link_costycnc(testo_video):
    links = []
    try:
        soup = BeautifulSoup(requests.get("https://costycnc.it", timeout=8).text, "html.parser")
        parole = set(re.findall(r"[a-zA-Z]{4,}", testo_video.lower()))
        cand, visti = [], set()
        for a in soup.find_all("a", href=True):
            href, tit = urljoin("https://costycnc.it", a["href"]), a.get_text(" ", strip=True)
            if "costycnc.it" in href and len(tit) > 4 and href not in visti:
                visti.add(href)
                sc = sum(1 for w in parole if w in tit.lower() or w in href.lower())
                if sc > 0: cand.append((sc, tit, href))
        cand.sort(reverse=True, key=lambda x: x[0])
        links = [f"- {t}: {u}" for _, t, u in cand[:4]]
    except Exception:
        pass
    return "\n".join(links) if links else "- CostyCNC Web Software: https://costycnc.it"

def run_colab():
    if not os.path.exists(VIDEO_LOW_FILE) or not os.path.exists(PROMPT_FILE):
        print(f"⚠️ Carica '{VIDEO_LOW_FILE}' e '{PROMPT_FILE}' su Colab!")
        return

    api_key = userdata.get("GEMINI_API_KEY")
    os.environ["GOOGLE_GENAI_API_VERSION"] = "v1beta"
    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
    with open(PROMPT_FILE, "r", encoding="utf-8") as f:
        prompt_utente = f.read().strip()

    print("1/3 - Analisi video leggero con Gemini...")
    video_up = client.files.upload(file=VIDEO_LOW_FILE)
    while video_up.state.name == "PROCESSING":
        time.sleep(3)
        video_up = client.files.get(name=video_up.name)
    resp = client.models.generate_content(
        model="gemini-3-flash-preview",
        contents=[video_up, prompt_utente],
        config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=VideoPlan, temperature=0.2, media_resolution="MEDIA_RESOLUTION_HIGH"),
    )
    client.files.delete(name=video_up.name)
    plan = json.loads(resp.text)

    clips = plan.get("keep_clips", [])
    hook_str, hook_narr = plan.get("hook", ""), plan.get("hook_narration", "").strip()
    outro_narr = plan.get("outro_narration", "Grazie per aver guardato! Iscriviti al canale!").strip()
    plan["is_it"] = PIPER_VOICE.startswith("it_")

    curr_new_ms = 0
    timeline_map = []
    if hook_str and "-" in hook_str:
        hs, he = [to_ms(x) for x in hook_str.split("-")]
        if he > hs:
            curr_new_ms += (he - hs)

    for c in clips:
        s_ms, e_ms = to_ms(c["start"]), to_ms(c["end"])
        spd = min(2.0, max(0.5, float(c.get("speed", 1.0)) or 1.0))
        c["speed"] = spd
        if e_ms > s_ms:
            timeline_map.append(curr_new_ms)
            curr_new_ms += int((e_ms - s_ms) / spd)

    with tempfile.TemporaryDirectory() as tmp:
        print(f"2/3 - Generazione voce locale ({PIPER_VOICE})...")
        onnx_path = prepara_modello_piper(PIPER_VOICE)
        voce_piper = PiperVoice.load(onnx_path)
        syn_cfg = SynthesisConfig(length_scale=0.90)

        final_audio, curr_audio_ms, srt_lines, full_narr = AudioSegment.empty(), 0, [], []

        if hook_narr:
            full_narr.append(hook_narr)
            wh = os.path.join(tmp, "v_hook.wav")
            genera_voce(voce_piper, syn_cfg, hook_narr, wh)
            ha = AudioSegment.from_wav(wh)
            final_audio += ha
            curr_audio_ms = len(ha)
            srt_lines.append(f"1\n{ms_to_srt(0)} --> {ms_to_srt(curr_audio_ms)}\n{hook_narr}\n")

        valid_clips = [c for c in clips if to_ms(c["end"]) > to_ms(c["start"])]
        for idx, c in enumerate(valid_clips):
            txt, t_ms = c.get("narration", "").strip(), timeline_map[idx]
            if txt:
                full_narr.append(txt)
                wav = os.path.join(tmp, f"v_{idx}.wav")
                genera_voce(voce_piper, syn_cfg, txt, wav)
                ca = AudioSegment.from_wav(wav)
                st_ms = max(t_ms, curr_audio_ms + 150)
                if st_ms > curr_audio_ms:
                    final_audio += AudioSegment.silent(duration=(st_ms - curr_audio_ms))
                    curr_audio_ms = st_ms
                final_audio += ca
                en_ms = curr_audio_ms + len(ca)
                curr_audio_ms = en_ms
                srt_lines.append(f"{len(srt_lines)+1}\n{ms_to_srt(st_ms)} --> {ms_to_srt(en_ms)}\n{txt}\n")

        wo = os.path.join(tmp, "v_outro.wav")
        genera_voce(voce_piper, syn_cfg, outro_narr, wo)
        oa = AudioSegment.from_wav(wo)
        outro_dur_sec = max(5.5, (len(oa) / 1000.0) + 1.0)
        plan["outro_dur_sec"] = outro_dur_sec

        o_st = max(curr_new_ms, curr_audio_ms) + 200
        if o_st > curr_audio_ms:
            final_audio += AudioSegment.silent(duration=(o_st - curr_audio_ms))
        final_audio += oa
        srt_lines.append(f"{len(srt_lines)+1}\n{ms_to_srt(o_st)} --> {ms_to_srt(o_st + len(oa))}\n{outro_narr}\n")

        tot_ms = curr_new_ms + int(outro_dur_sec * 1000)
        if len(final_audio) < tot_ms:
            final_audio += AudioSegment.silent(duration=(tot_ms - len(final_audio)))

        if os.path.exists(MUSIC_FILE):
            bg = AudioSegment.from_file(MUSIC_FILE) - 12
            while len(bg) < len(final_audio): bg += bg
            bg = bg[:len(final_audio)].fade_in(1000).fade_out(2500)
        else:
            bw = os.path.join(tmp, "bg.wav")
            genera_musica_sottofondo(len(final_audio), bw)
            bg = AudioSegment.from_wav(bw)[:len(final_audio)]

        ducked = AudioSegment.empty()
        for pos in range(0, len(final_audio), 100):
            vc, mc = final_audio[pos:pos+100], bg[pos:pos+100]
            ducked += (mc - 7) if vc.dBFS > -40 else mc
        mixed = ducked.overlay(final_audio)
        mixed.export(AUDIO_OUT, format="mp3", bitrate="192k")

    print("3/3 - Salvataggio JSON, SRT e Descrizione SEO...")
    with open(JSON_OUT, "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2, ensure_ascii=False)
    with open(SRT_OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(srt_lines))

    links_s = trova_link_costycnc(" ".join(full_narr))
    with open(DESC_OUT, "w", encoding="utf-8") as f:
        f.write("=== TITOLI CONSIGLIATI ===\n")
        for i, t in enumerate(plan.get("titles", []), 1):
            f.write(f"{i}. {t}\n")
        f.write("\n=== DESCRIZIONE YOUTUBE ===\n" + plan.get("description", "") + "\n\n=== LINK PERTINENTI ===\n" + links_s + "\n")

    files.download(JSON_OUT)
    files.download(AUDIO_OUT)
    files.download(SRT_OUT)
    files.download(DESC_OUT)

if __name__ == "__main__":
    run_colab()
