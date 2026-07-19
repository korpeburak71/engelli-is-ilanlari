# Backend'i GitHub + Render'a taşıma

## 1) GitHub'a push

Bu klasörün içinde (app.py'nin olduğu yerde):

```bash
git init
git add .
git commit -m "İlk sürüm"
git branch -M main
git remote add origin https://github.com/KULLANICI_ADIN/engelli-is-ilanlari.git
git push -u origin main
```

`KULLANICI_ADIN` kısmını kendi GitHub kullanıcı adınla değiştir. Repo'yu
GitHub'da önceden boş olarak oluşturmuş olman gerekiyor (README eklemeden).

> `ilanlar.db` dosyasını repoya eklemeni önermiyorum — `.gitignore`
> dosyası bunu zaten dışarıda bırakıyor (aşağıda).

## 2) Render'da servis oluşturma

1. [render.com](https://render.com) → **New +** → **Web Service**
2. GitHub reponu seç (`engelli-is-ilanlari`)
3. Ayarlar:
   - **Environment:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn app:app`
   - **Instance Type:** Free (yeterli, tek kullanıcı için)
4. **Create Web Service** → Render otomatik build edip birkaç dakikada
   yayına alır. Sana `https://engelli-is-ilanlari-XXXX.onrender.com`
   gibi bir URL verir.

### ⚠️ Bilmen gereken 2 önemli sınır

- **Free plan'de sunucu 15 dakika hareketsiz kalınca uykuya geçer.**
  Uygulaman ilk istekte 20-50 saniye "uyanma" gecikmesi yaşayabilir.
  Bunu normal karşıla, hata değil.
- **SQLite veritabanı (`ilanlar.db`) kalıcı değildir.** Render'ın free
  plan'inde her yeniden deploy'da (kod push ettiğinde) disk sıfırlanır,
  yani kayıtlı ilanlar silinir. Bunu önemsiyorsan ileride Render'ın
  ücretli "Persistent Disk" eklentisine veya PostgreSQL'e geçmemiz
  gerekir — şimdilik bunu bilerek ilerliyoruz.

## 3) Native uygulamayı bu URL'ye bağlama

Render sana verdiği URL'yi `mobile/src/config.js` dosyasındaki
`API_BASE_URL` değişkenine yapıştır (aşağıdaki mobil bölüme bak).

## 4) Her kod değişikliğinden sonra

```bash
git add .
git commit -m "değişiklik açıklaması"
git push
```

Render, `main` branch'ine her push'ta otomatik olarak yeniden deploy
eder (Auto-Deploy ayarı açık geliyor, kapatmadıysan).
