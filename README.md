# platform-sketch

Give it a company's web address and get a clickable example of their platform, with made-up data.

![The Fernhollow example: a green side menu, four tiles and a repair board](example/fernhollow.png)

*Fernhollow is a company I made up. Its files are in [`example/fernhollow`](example/fernhollow).*

What it does for you:

- **Goes over everything public.** Their videos, site, docs, screenshots and blog posts, plus the reviews and press it finds. It follows robots.txt
- **Copies the look.** Colors, menu and layout come from the product's own screenshots first, then from the site
- **Tells you what's a guess.** Every screen, block and color is marked seen, described or guessed
- **Actually works.** Search, filter, open a row, add one, change one

It's only as good as what the company shows. Few screenshots means more guesses, and old ones mean an old look.

## Try it

Needs Claude Code and Python 3.10 or later (`py -3` in place of `python3` on Windows), plus [ffmpeg](https://ffmpeg.org) if you want videos.

```bash
python3 -m pip install pillow playwright yt-dlp
claude plugin install platform-sketch --marketplace guy-product/platform-sketch
```

Then ask Claude Code:

```text
Sketch the platform of example.com
```

You get one HTML page to click through and an `EVIDENCE.md` with the source of every part. Each page has a banner saying it's unofficial, so keep it for your own use.

No Chrome or Edge? Run `python3 -m playwright install chromium` once.

## Tests

```bash
python3 -m unittest discover -s tests
```

## License

MIT
