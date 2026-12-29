# API writer providers

The GitHub Actions API-writer path uses **OpenAI GPT by default**. It does not use the signed-in ChatGPT web session; it calls the OpenAI API using a repository secret.

## Default: OpenAI GPT

In GitHub, open **Settings → Secrets and variables → Actions → Secrets** and add:

- `OPENAI_API_KEY`: an API key from the OpenAI API Platform.

The default model is `gpt-6.3-astra`. You can override it with the repository variable `OPENAI_MODEL`.

The workflow references `secrets.OPENAI_API_KEY`. Do not paste the key into chat or commit it to the repository. ChatGPT subscription billing and API Platform billing are separate.

## Switch to Claude Opus 5.5 later

When the Anthropic API key is available:

1. Add `ANTHROPIC_API_KEY` under **Settings → Secrets and variables → Actions → Secrets**.
2. Add or update the repository variable `WRITER_PROVIDER` to `claude`.
3. Keep `CLAUDE_MODEL` unset to use the configured default `claude-opus-5-5`, or set that variable explicitly to `claude-opus-5-5`.
4. Run **Actions → Weekly plan + write (API writer) → Run workflow** and check the **Check the writer** step. It should report `claude (claude-opus-5-5)`.

No source-code change is needed for this provider switch.

## Other supported provider

Set repository variable `WRITER_PROVIDER` to `gemini` to use the Google Gemini API. The required key is `GEMINI_API_KEY`.

## Local runs

In your local `.env`, use:

```dotenv
WRITER=openai
OPENAI_API_KEY=your-key
OPENAI_MODEL=gpt-6.3-astra
```

To use Claude locally later, set `WRITER=claude` and add `ANTHROPIC_API_KEY`.

Run `python run.py writer-check` to verify the selected provider and API key before generating content.

## What uses this provider

The shared writer is used for weekly topic plans, carousel copy, Shorts/Reels scripts, long-video scripts, seasonal-calendar refreshes and the weekly analytics summary. Video narration still uses the separate voice provider configured under `shorts.voice` in `config/brand.yaml`.
