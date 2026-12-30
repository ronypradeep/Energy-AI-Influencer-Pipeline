# PULSE | AI Energy Newsroom

PULSE is a hackathon prototype that turns recent energy reports into one vertical English video. Nova, an animated presenter, narrates up to three stories with on-screen captions. The local dashboard lets reviewers play the video, check source links and download the MP4.

## System architecture

```mermaid
flowchart TD
    A["Startup, manual refresh or daily timer"] --> B["Fetch publisher RSS feeds"]
    B --> C{"Eligible stories in the last 24 hours?"}
    C -->|Yes| D["Select up to three distinct stories"]
    C -->|No| E{"Eligible stories from the previous seven days?"}
    E -->|Yes| D
    E -->|No| F["Show status and skip rendering"]
    D --> G["Rank sentences and write one English script"]
    G --> H["Synthesize speech locally"]
    H --> I["Animate Nova and time captions with Pillow"]
    H --> J["Combine audio and frames with FFmpeg"]
    I --> J
    J --> K["Preview and download the vertical MP4"]
    D --> L["Collect publication dates and source links"]
    L --> M["Review the caption on the dashboard"]
    K --> M
```

The browser dashboard communicates with `dashboard.py`, which schedules each run. `sources.py` collects reports, `news.py` filters and ranks text, and `pulse_auto.py` produces the narration and video. The dashboard leaves publication to the reviewer.

## Run on Windows

Extract the project first. Install Python 3.10–3.12 and enable an English desktop speech voice. Double-click Start.bat, or open a terminal in the project folder and run the following commands.

```powershell
python -m pip install -r requirements.txt
python dashboard.py
```

Keep the terminal open. If the browser does not open, visit the local address printed in the terminal. Press Ctrl+C to stop. The app uses Windows PowerShell System.Speech and Arial Bold. On Linux, install FFmpeg with Flite SLT and DejaVu Sans Bold.

## Workflow

1. Read publisher RSS feeds on startup, refresh and every 24 hours while the computer and server stay awake.
2. Search the past 24 hours first. If no article qualifies, search back up to seven days. Publisher availability and timestamps affect results. No sample stories are included.
3. Select up to three distinct stories. Choosing a headline manually makes it the lead story.
4. Extract sentences from articles and prepare narration. The app can add general educational context about possible AI uses. Some reports cover energy projects without confirmed AI use.
5. Synthesize speech locally and draw animated frames with Pillow. Encode the vertical MP4 with FFmpeg, targeting 59.5 seconds.
6. Review the Reel and its caption in the browser. Output files are saved locally under episodes/.

## Scope and limitations

The prototype uses keyword filtering and extractive text ranking. The presenter’s mouth follows audio volume. Review claims, attribution and rights before sharing. Independent fact-checking, multilingual generation, precise lip sync and automatic Instagram publishing remain future work. AI tools assisted development and debugging.
