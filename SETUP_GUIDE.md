# Daily LinkedIn + Instagram Auto-Post: bina Claude ke

Ye setup **GitHub Actions** par roz subah **10:37 AM (IST)** apne aap chalta hai. Aapka computer on hona zaroori nahi hai.

| Kaam | Ab kaun karega | Kharcha |
|---|---|---|
| Trending tax/GST news dhoondhna | Google News RSS + Gemini (Google Search ke saath) | Free |
| Facts verify karna, post likhna (Hinglish, ICAI rules) | Google Gemini API | Free tier kaafi hai |
| 5-slide carousel banana | Same design, Python + Playwright | Free |
| LinkedIn post | LinkedIn ki official API | Free |
| Instagram carousel | Instagram Graph API (Meta) | Free |
| Aapko report bhejna | Telegram bot (optional) + GitHub email agar kuch fail ho | Free |

---

## Step 1: GitHub repo banaiye (10 min)
1. https://github.com par free account banaiye (agar nahi hai).
2. **New repository** → naam `social-autopost` → **Public** chuniye.
   (Instagram ko images ek public link se chahiye, isliye public. Aapke tokens/passwords repo mein nahi jaate, wo "Secrets" mein safe rehte hain.)
3. **uploading an existing file** par click karke is folder ki saari files drag-drop kariye (`.github` folder bhi zaroor upload ho).
4. Repo → **Settings → Actions → General → Workflow permissions → "Read and write permissions"** → Save.

## Step 2: Gemini API key (5 min, free)
1. https://aistudio.google.com/apikey → **Create API key**.
2. Repo → **Settings → Secrets and variables → Actions → New repository secret**
   Name: `GEMINI_API_KEY`, Value: wo key.

> OpenAI (ChatGPT) use karna ho to: secret `OPENAI_API_KEY` daaliye, aur **Variables** tab mein `AI_PROVIDER` = `openai`.
> Gemini ka naya model aaye to Variables mein `GEMINI_MODEL` badal sakte hain.

## Step 3: LinkedIn token (15 min)
1. https://www.linkedin.com/developers/apps → **Create app**. LinkedIn app ke liye ek Company Page maangta hai; apni firm ka page de dijiye.
2. App → **Products** tab → **"Share on LinkedIn"** aur **"Sign In with LinkedIn using OpenID Connect"** dono request/add kariye.
3. **Auth** tab → Authorized redirect URLs mein add kariye: `http://localhost:8765/callback`
4. Apne computer par (Python installed ho):
   ```
   pip install requests
   python tools/get_linkedin_token.py
   ```
   Client ID + Secret daaliye, browser mein **Allow** dabaiye, aur jo token print ho use secret `LINKEDIN_ACCESS_TOKEN` mein daal dijiye.

⚠️ **LinkedIn token 60 din chalta hai.** Har ~55 din baad Step 3.4 dobara kariye (2 min ka kaam). Token expire hone par Telegram/email par "LinkedIn fail" aa jayega.

## Step 4: Instagram token (20 min, ek hi baar)
1. Instagram app → @applygstregistration → Settings → **Account type: Professional (Business)** hona chahiye.
2. Isko ek **Facebook Page** se link kariye (Instagram → Settings → Accounts Center, ya FB Page settings → Linked accounts).
3. https://developers.facebook.com → **My Apps → Create App** → type **Business**.
4. https://developers.facebook.com/tools/explorer kholiye → apna app chuniye → permissions add kariye:
   `instagram_basic, instagram_content_publish, pages_show_list, pages_read_engagement` → **Generate Access Token**.
   (`business_management` sirf tab add kariye jab iske bina aapka Page list mein na aaye. Kam permission matlab kam risk.)
5. Apne computer par:
   ```
   python tools/get_instagram_token.py
   ```
   App ID, App Secret (App settings → Basic) aur Explorer wala token daaliye. Ye `IG_USER_ID` aur `IG_ACCESS_TOKEN` print karega. Dono ko GitHub secrets mein daal dijiye.
   Ye token expire nahi hota (jab tak FB password ya permissions na badlein).

## Step 5: Telegram par report (optional, 5 min)
1. Telegram mein **@BotFather** → `/newbot` → token mil jayega → secret `TELEGRAM_BOT_TOKEN`.
2. Apne naye bot ko "hi" bhejiye, phir browser mein `https://api.telegram.org/bot<TOKEN>/getUpdates` kholiye. Wahan `"chat":{"id":12345...}` wala number secret `TELEGRAM_CHAT_ID` mein daaliye.

Roz aapko topic, LinkedIn post, Instagram link aur cover slide Telegram par mil jayegi.

## Step 6: Test, phir chalu
1. Repo → **Actions** tab → "Daily LinkedIn + Instagram post" → **Run workflow** → `dry_run` = `true`.
   Ye sirf content aur slides banayega, post nahi karega. Repo ke `posts/<aaj ki date>/` folder mein slides dekh lijiye.
2. Sab theek lage to ek baar `dry_run` = `false` se chalaiye. Ab ye asli post karega.
3. Bas. Ab ye roz 10:37 AM apne aap chalega.

## Jab ye chal jaaye
Claude wala scheduled task **"LinkedIn + Instagram daily post"** band kar dijiye, warna dono jagah se double post ho jayega.

## Badlav kaise karein
- **Time badalna:** `.github/workflows/daily-post.yml` mein `cron: "7 5 * * *"` (UTC mein hai; IST = UTC + 5:30).
- **Likhne ka style / rules / weekday themes:** `prompts/content_prompt.md`
- **Naam, firm, areas, Instagram handle:** `config.json`
- **Purane posts ka record:** `state/history.json`. Isi se same topic repeat nahi hota.

## Dhyan rakhne wali baatein
- Ye **bina review ke publish** karta hai, jaisa abhi ho raha hai. Code mein ek automatic check hai jo "best / expert / specialist / guarantee / contact us / DM / call now / phone number / website link" jaise shabd milne par post rok deta hai (ICAI rules). Lekin facts ki galti AI se bhi ho sakti hai, isliye Telegram report roz ek nazar dekh lijiye.
- Gemini ki research Claude jitni gehri nahi ho sakti. Pehle 1-2 hafte quality check kariye. Zaroorat ho to `prompts/content_prompt.md` mein instructions badaliye, ya OpenAI par switch kariye.
- LinkedIn par sirf text post jaata hai (jaise abhi). Instagram par 5-slide carousel.

---

## 🔒 Security: ye zaroor kariye

**Sabse zaroori: 2-Step Verification (2FA) chalu kariye** in 4 accounts par: **GitHub, Facebook/Meta, Instagram, LinkedIn**.
Hack hone ka sabse bada raasta inhi accounts ka password chori hona hai. 2FA ke saath sirf password se koi login nahi kar payega.

**Tokens / keys kabhi kisi ko mat bhejiye.** WhatsApp, email ya kisi chat (Claude bhi) mein bhi nahi. Sirf GitHub → Settings → Secrets mein daaliye.
Agar galti se kahin chala jaaye:
- LinkedIn: linkedin.com → Settings → Data privacy → Permitted services → app **Remove**, phir naya token banaiye.
- Instagram/Facebook: Facebook → Settings → Business integrations / Apps and websites → app **Remove**, ya Facebook password badaliye (isse token turant band ho jaata hai).
- Gemini: aistudio.google.com/apikey → key **Delete**, nayi banaiye.
- Telegram: @BotFather → `/revoke`.

**Gemini/OpenAI par billing (card) mat jodiye.** Free tier mein key chori bhi ho jaaye to aapka paisa nahi katega. OpenAI use karein to monthly spending limit (jaise $5) zaroor set kariye.

**GitHub repo mein kisi ko collaborator mat banaiye.** Public repo ko duniya sirf *padh* sakti hai, badal ya chala nahi sakti. Workflow sirf schedule aur aapke "Run workflow" button se chalta hai. Bahar ke log Pull Request bhej kar ise nahi chala sakte, na secrets dekh sakte hain.

**Meta App Secret aur LinkedIn Client Secret** sirf token banate waqt chahiye. Unhe GitHub mein mat daaliye, apne paas safe rakhiye.

**Agar kabhi ajeeb post dikhe:** turant GitHub repo → **Actions → Daily LinkedIn + Instagram post → "..." → Disable workflow**. Phir post delete kariye aur upar wale tarike se tokens badaliye.

### Code mein kya suraksha hai
- Tokens kabhi code ya repo mein nahi likhe jaate. Sirf GitHub Secrets mein rehte hain, aur logs mein GitHub unhe `***` kar deta hai.
- Error messages aur Telegram report se bhi saare tokens apne aap hata diye jaate hain.
- AI ko tokens kabhi nahi dikhaye jaate. Wo sirf text likhta hai.
- **Fake news / hacker wale article se bachav:** post publish hone se pehle code check karta hai. Koi bhi link (http, www, bit.ly, wa.me), dusre ka @handle, phone number, UPI/payment, OTP/password, lottery/crypto/giveaway jaise shabd, ya ICAI ke mana shabd mile → post **nahi** hogi.
- Slides mein AI ka likha koi HTML/script chal nahi sakta. Sab plain text ki tarah dikhta hai.
- GitHub Actions aur Python packages ke fixed versions lock kiye gaye hain, taaki koi naya kharab version apne aap na aa jaaye.
