# Hybrid AI Video Dubbing & Auto-Editing Pipeline (Colab + Local PC)

An automated workflow to analyze, cut, speed up repetitive steps, and generate AI voiceovers (Italian & English) for tutorial videos using **Google Gemini** and **Piper TTS** on Google Colab (`colab*research*google*com`), while rendering the final high-resolution video locally on your PC using **FFmpeg** (with hardware acceleration support).

---

## Repository Files

* **`1genera_con_colab-video compresso con watsapp.py`**: Runs on **Google Colab**. Analyzes a lightweight video (`video_low_watsapp.mp4`) using Gemini AI, generates the editing timeline (`piano_montaggio.json`), local neural voiceover + background music (`audio_completo.mp3`), subtitles (`subtitles.srt`), and YouTube SEO metadata (`descrizione_youtube.txt`).
* **`2finale con video originale.py`**: Runs on your **Local PC**. Cuts, speeds up repetitive sections, adds overlays/outro (`costycnc*it`), and merges the generated audio track directly onto your original high-resolution video (`video_originale.mp4`).
* **`prompt.txt`**: Customizable instructions telling Gemini how to structure the hook, cut boring parts, apply speed-ups (up to `2.0x`), and write synchronized narration and YouTube chapters.

---

## Step-by-Step Workflow

### Step 1: Cloud Analysis & Audio Generation (Google Colab)

1. **Prepare a lightweight video:**
   * If your original video is **already under 50–100 MB**, you don't even need to compress it—just rename a copy to `video_low_watsapp.mp4` and upload it directly.
   * For larger files, send the original video to yourself via WhatsApp (enable **HD** if the video contains small screen text) and download it, or use any other video compression tool to reduce the file size. Rename the resulting file to `video_low_watsapp.mp4` (or match the filename set inside the script).
2. **Customize `prompt.txt`:** Edit the top section (`CONTESTO EDUCATIVO DEL VIDEO`) to match your video's topic.
3. **Open Google Colab** (`colab*research*google*com`) and install the required dependencies:
   ```bash
   !pip install -q google-genai pydantic piper-tts pydub beautifulsoup4 requests
   !apt-get -qq install -y ffmpeg
   ```
4. **Configure your API Key:** Add `GEMINI_API_KEY` in Colab's **Secrets** (key icon on the left sidebar) and enable notebook access.
5. **Upload & Run:** Upload `video_low_watsapp.mp4`, `prompt.txt` (and optionally a custom `music.mp3` background track), then run **`1genera_con_colab-video compresso con watsapp.py`**.
6. Colab will automatically download 4 lightweight files:
   * `piano_montaggio.json`
   * `audio_completo.mp3`
   * `subtitles.srt`
   * `descrizione_youtube.txt`

---

### Step 2: High-Quality Video Rendering (Local PC)

1. **Install local Python dependencies** (only needed once):
   ```bash
   pip install imageio-ffmpeg pillow beautifulsoup4 requests
   ```
2. **Prepare your folder:** Place **`2finale con video originale.py`**, your original high-resolution video (`video_originale.mp4`), `piano_montaggio.json`, and `audio_completo.mp3` in the same folder. *(Make sure the video filename inside the script matches `video_originale.mp4`)*.
3. **Run the script:**
   ```bash
   python "2finale con video originale.py"
   ```
   The script automatically detects hardware acceleration (such as **Intel Iris Xe `h264_qsv`**) and exports the final high-resolution video (`Video_Finale_HQ_YYYYMMDD_HHMMSS.mp4`).

---

## Voice & Language Options

Inside the Colab script, change `PIPER_VOICE` to switch narrator voice and language (remember to match the language in `prompt.txt`):

* `"it_IT-paola-medium"` — Italian (Female)
* `"it_IT-riccardo-x_low"` — Italian (Male)
* `"en_US-ryan-medium"` — English (Male)

