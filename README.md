# AI Energy Reels

Daily multilingual Instagram Reels pipeline covering AI in energy exploration.

## Architecture

![architecture](architecturee.png)

## Pipeline stages

1. RSS ingestion from energy and technology outlets
2. Multi-source fact-check with confidence threshold
3. 60-second English script generation
4. Localization into Spanish, Hindi, Arabic with back-translation QA
5. AI avatar video rendering in 9:16
6. Instagram Graph API publishing

## Deliverables

- Architecture diagram: `architecture.png`
- Execution log: `logs/run_2026-12-17.log`
- Instagram handle: [@your_handle](https://instagram.com/your_handle)
- Setup and risks: `docs/instagram_setup.md`

## Limitations

- Human review checkpoint required before publish
- HeyGen avatar rendering is a paid service, not executed in this run
- Instagram publishing was tested manually, see docs

## Setup

Copy `.env.example` to `.env` and fill in real credentials. Run `pip install -r requirements.txt`. Start with `python pipeline.py`.