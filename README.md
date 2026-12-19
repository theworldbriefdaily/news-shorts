# Daily news Shorts: two channels, two income strategies

Every morning at **6:45 AM IST**, GitHub (free) makes **two different videos** from the day's world news:

| | **YouTube Shorts: "Planet Wise Money"** | **Instagram Reels: "Planet Wise Exams"** |
|---|---|---|
| Earns from | YouTube ad revenue + affiliate links | Brand deals (ed-tech/exam prep) + affiliate links |
| Content | 3 world stories, each with a **"₹ Aapki jeb par asar"** (impact on your money) card | 4 exam-relevant stories, each with an **"Exam fact"** card, plus an **MCQ quiz** with countdown and answer reveal |
| Why | Money, economy and tech topics usually attract higher ad rates | Exam aspirants save, share and comment, which attracts sponsors and helps reach |
| Ends with | "Subscribe karo" + channel link | "Save & Follow" + "link in bio" |

Both videos point viewers to a **free link page** (GitHub Pages) that the system rebuilds every day. The page has
today's stories, sources, quiz answers and **your affiliate products**. You need this page because links in Shorts
descriptions and Instagram captions **can't be clicked**. Viewers reach it through your YouTube channel links and your Instagram bio.

```
News feeds -> Gemini writes 2 different Hinglish scripts -> Edge voice -> animation (globe, cards, captions, quiz)
  -> YouTube upload + Instagram Reel post -> link page updated -> history saved (no repeat stories)
```

Cost: Rs 0. One run takes about 6–8 minutes of GitHub Actions time.

---

## Setup

### 1. GitHub (make the repo **Public**)
Create a free account at github.com, then create a new **public** repository named `news-shorts`.
Upload this folder with **GitHub Desktop**.
- It needs to be public because free GitHub Pages (your link page) only works for public repos.
  Your passwords and keys are stored in *Secrets*, which stay hidden even in a public repo.
- `client_secret.json` is blocked from upload by `.gitignore`.

### 2. Gemini key (writes the scripts)
Go to aistudio.google.com, then **Get API key**. In your repo, go to **Settings > Secrets and variables > Actions > New repository secret**
and add `GEMINI_API_KEY`.

### 3. YouTube (use a NEW channel for this)
1. On YouTube, create a new channel under your account (profile > Settings > *Add or manage channels*).
2. In console.cloud.google.com: create a project, then enable **YouTube Data API v3**.
3. On the OAuth consent screen: choose **External**, add your Gmail as a test user, then on *Audience* click **Publish app** (this stops the login from expiring every 7 days).
4. *Clients > Create client > Desktop app*. Download the file, rename it to `client_secret.json` and put it in this folder.
5. On your PC: `pip install google-auth-oauthlib` and then `python get_token.py`. **Choose the news channel** when asked.
   Add the 3 printed values as secrets: `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`.
6. **Audit:** uploads from a new API project are locked to *Private*. Submit the free audit form at
   https://support.google.com/youtube/contact/yt_api_form ("personal tool, 1 original Short/day to my own channel").
   Until it's approved, keep `"publish": false` for YouTube and upload the video by hand (see step 7).

### 4. Instagram
1. In the Instagram app: **Settings > Account type > Switch to Professional > Creator** (or Business).
2. Create a **Facebook Page** (it can be simple) and link it: Instagram > Settings > *Accounts Center* / Page > *Linked accounts*.
3. Go to developers.facebook.com, then **Create App** with the *Business* type. Add the **Instagram** product (choose *API setup with Facebook Login*).
   While the app is in development mode, it works for accounts that have a role on the app (that's you), so no App Review is needed for your own account.
4. Open **Graph API Explorer**, pick your app, and click *Generate Access Token* with these permissions:
   `instagram_basic, instagram_content_publish, pages_show_list, pages_read_engagement, business_management`.
5. On your PC: `pip install requests` and then `python ig_setup.py APP_ID APP_SECRET THAT_TOKEN`.
   Add the printed values as secrets: `IG_USER_ID` and `IG_PAGE_TOKEN` (this Page token doesn't expire).
6. Set `"publish": true` for instagram in `settings.json` after your first test run looks good.

### 5. Link page (GitHub Pages) + affiliate links
1. After the first run creates the `docs/` folder: go to repo **Settings > Pages > Deploy from a branch > `main` / `docs`**.
   Your page will be at `https://YOUR-USERNAME.github.io/news-shorts/`. Put this URL in `settings.json` as `site_url`.
2. Put the page link in your **Instagram bio** and in **YouTube > Customise channel > Links**.
3. Join affiliate programs (free):
   - **Amazon Associates India** (affiliate-program.amazon.in): books, atlases, gadgets
   - **Flipkart affiliate**, or an aggregator like **EarnKaro / Cuelinks** (many stores in one)
   - Later: **YouTube Shopping affiliate** in YouTube Studio once you're eligible. It lets you tag Flipkart/Amazon products directly on Shorts.
4. Paste your affiliate links into `affiliate_products` in `settings.json` (`url` field). Products with an empty `url` stay hidden.
   `tracks` controls which section a product appears in, and `topics` puts it first when it matches today's news.
5. ⚠️ **Don't** add broker, demat, mutual-fund, trading-app or crypto referral links. SEBI rules bar regulated
   finance firms from paying unregistered influencers, and the YouTube script is written to never give investment advice.

### 6. Personalise `settings.json`
Under `tracks.youtube` / `tracks.instagram`: `brand`, `handle`, `stories`, colours (`accent`, `base`), the intro and outro
text, `hashtags`, and `publish`. Shared settings: `voice` (`hi-IN-SwaraNeural` female or `hi-IN-MadhurNeural` male), `music_volume`, `feeds`.

### 7. Test, and post by hand while waiting for the audit
**Actions > Daily News Shorts > Run workflow** (leave *publish* unticked). After about 8 minutes, open the run and download **Artifacts**.
Inside you'll find both MP4s plus `post_text.txt`, which has the ready-to-paste title, description, caption and hashtags.
To change the daily time, edit the `cron` line in `.github/workflows/daily-short.yml` (the time is in UTC).

Offline test on your PC: `python -m src.main --sample` renders both sample videos without needing the internet.

---

## Tips for earning more
- **YouTube:** ad money needs YPP (1,000 subscribers + a high Shorts-view threshold). Add one longer explainer video
  a week in your own voice. Long videos earn more per view and their description links **are** clickable.
- **Instagram:** reply to the quiz comments. Once you have about 5–10k engaged followers, pitch exam-prep/ed-tech brands with your stats
  (saves, shares, followers' age and city from Insights). Gifts unlock around 500 followers and Subscriptions at 10k.
- Check facts in the first weeks. The sources are listed on the link page and in the descriptions.
- Fully automated channels can be refused monetisation as "mass-produced". Your own voice or face once or twice a week helps a lot.

## Files
```
src/news.py           fetch + de-duplicate headlines
src/script_writer.py  Gemini prompts: "money" (YouTube) and "exam" (Instagram)
src/voice.py          voice, timing, generated music
src/render.py         all animation (cards, globe, quiz)
src/upload.py         YouTube upload
src/instagram.py      Instagram Reel publishing
src/site.py           link page (docs/index.html)
src/main.py           runs everything
get_token.py          one-time YouTube login
ig_setup.py           one-time Instagram token
```

## Troubleshooting
- **YouTube `invalid_grant`**: publish the OAuth app (step 3.3), then run `get_token.py` again and update the secret.
- **Instagram error about permissions**: generate the Explorer token again with all 5 permissions, then run `ig_setup.py` again.
- **Gemini model not found**: update `gemini_models` with a current model name from aistudio.google.com.
- One platform failing doesn't stop the other. The run log on the Actions page shows which one failed.
