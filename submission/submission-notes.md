# Round 2 submission checklist

## Links and files
- GitHub: https://github.com/sanskar01gupta/the-unheard
- YouTube demo: `[paste after upload - public or unlisted, max 3 minutes]`
- Pitch deck PDF: `submission/The-Unheard-Pitch-Deck.pdf` (8 slides, 13 KB, text-based)
- Live link: optional - Vercel deployment prepared in `pyproject.toml`; paste URL once the live check passes

## Form fields to fill
| Field | Value |
| --- | --- |
| Build type | New idea (choose "Extension of Round 1 idea" only if your Round 1 idea was The Unheard) |
| Project name | The Unheard |
| Theme | Healthcare access |
| State | Uttar Pradesh |
| Team member | Working - `[company name]` |
| GitHub URL | https://github.com/sanskar01gupta/the-unheard |
| YouTube URL | `[after upload]` |
| Deck PDF | submission/The-Unheard-Pitch-Deck.pdf |
| Live link | Optional - Vercel URL once verified, otherwise blank |

## Build requirement check
- Public repo - confirmed
- `docker-compose.yml` present - confirmed
- Maps port `8000:8000` - confirmed
- Starts with no secret keys - confirmed; no `.env` in repo
- `.env.example` with placeholders - confirmed
- App shows its own main screen, not a default server page - confirmed
- Own code: 2,627+ lines - confirmed
- Demo video <= 3 minutes - script ready in `demo-video-script.md`
- Deck PDF <= 10 MB, text not images - confirmed (13 KB, selectable text)

## Still to do before submitting
1. Record the demo video using `demo-video-script.md` and upload it to YouTube (public or unlisted, <= 3 min).
2. Verify Docker on a fresh clone (see below). This is the only build check not yet done locally.
3. Fill the company name and paste the YouTube URL. If the Vercel live link works, paste that too.
4. Submit once before 30 Nov, 11:59 pm. Keep everything public until 2 Dec.

## Fresh-clone friend test
```bash
git clone https://github.com/sanskar01gupta/the-unheard.git
cd the-unheard
docker compose up --build
```
Then open http://localhost:8000. You should see the Welcome screen with no keys and no `.env`.

Note for local testing only: a `.env` with the optional DeepSeek key exists locally but is gitignored. Rename it before the Docker test if you want the exact keyless judge experience. `/api/health` should then show `llm: false`.

## Docker status on this machine
Docker Desktop is installed, but WSL2 was not installed at the time of writing. Install it with an elevated PowerShell:
```powershell
wsl --install
```
Then reboot and open Docker Desktop. After that, run the fresh-clone test above.
