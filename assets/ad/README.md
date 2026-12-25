# The film

`ad.html` is the whole film: one page whose picture at any moment is a function of the time (`seek(t)`). Open it in a browser to watch it without sound. The method comes from [Orbit's film](https://github.com/Omm28/Orbit/tree/main/docs/media/ad).

What is real in it, and what is drawn:

- **The app** is two screenshots (`shots/`) of runs on 25 December 2026 with `llama3.1:8b`. The search on the stamp is the one that was sent, and the name and address are what the border held back.
- **The guesses** are the local model's own. The person is made up: seven searches from `eval/dossier.json`, plus the festival search.
- **14 of 16** is the first score on the held-out questions in `eval/border.json` (see the main README). Both leaks have been fixed since.
- **Drawn:** the border scene, the big stamp and the camera.

To make it again (needs Node with Playwright, ffmpeg, and Python with numpy):

```bash
python assets/ad/soundtrack.py sound.wav
node assets/ad/render.js assets/omniquery-ad.mp4 sound.wav
```
