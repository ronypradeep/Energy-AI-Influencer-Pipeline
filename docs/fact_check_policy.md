# Fact Check Policy

Each article is verified against at least two independent sources. The LLM returns a JSON verdict with `legit`, `confidence`, and `key_facts`. Articles with confidence below 0.7 are skipped. If no article passes, the pipeline publishes nothing and notifies via Telegram.