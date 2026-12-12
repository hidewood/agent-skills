# Agent Skills

[Browse the live directory](README.md) · [Machine-readable catalog](catalog.json) · [Releases](https://github.com/hidewood/agent-skills/releases)

These workflows run from a shared checkout for Codex, DeepSeek Harness and Claude Code. Use Python 3.10 or later.

```sh
git clone https://github.com/hidewood/agent-skills.git
cd agent-skills
python tools/install.py
python tools/install.py --check
```

The installer creates user-level directory links and reports conflicting installations. Keep the checkout in place. After pulling changes, rerun the installer for new skills.

- **fitness-video-production** ranks ASR windows, checks burned captions and body landmarks, renders 30 fps landscape and portrait edits and verifies the shared audio track. See [CLI examples](skills/fitness-video-production/references/commands.md).
- **voice-production** caches a local Qwen3-TTS Base voice prompt from authorized speech and synthesizes individual narration lines.
- **obsidian-notes** checks local links and attachment ambiguity in a vault.
- **blog-publish** checks the staged set and proposed export files before a release.
- **academic-review** compares numeric claims and citation markers between two drafts.
- **shared-skill-index** resolves names, aliases and installation variants.
- **skill-auditor** checks skill structure and compares paired evaluation results.

For contributions, add a folder with a matching lowercase skill ID, a SKILL.md with YAML name and description, and any required scripts. Run `python -m pip install PyYAML`, `python tools/directory.py` and `python -m unittest discover -s evals`. After a push to main, the workflow regenerates the directory from public files. Keep audio, model weights, private profiles and credentials outside the checkout.

[MIT license](LICENSE)
