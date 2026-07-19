#!/bin/bash
# Bu script, backend kodunu GitHub'a push eder.
# Kullanımı:
#   cd backend
#   chmod +x setup-git.sh
#   ./setup-git.sh
set -e

cd "$(dirname "$0")"

echo "=== GitHub bilgilerin ==="
read -p "GitHub kullanıcı adın (ör. korpeburak71): " GH_USER
read -p "GitHub'a kayıtlı e-postan: " GH_EMAIL

git config --global user.name "$GH_USER"
git config --global user.email "$GH_EMAIL"

if [ ! -d ".git" ]; then
  git init
fi

git add .
git commit -m "İlk sürüm" || echo "(Zaten commit edilmiş, devam ediliyor)"
git branch -M main

if git remote get-url origin >/dev/null 2>&1; then
  git remote remove origin
fi
git remote add origin "https://github.com/$GH_USER/engelli-is-ilanlari.git"

echo ""
echo "=== Push ediliyor ==="
echo "GitHub şimdi kullanıcı adı ve şifre soracak."
echo "ŞİFRE YERİNE bir 'Personal Access Token' gir (normal GitHub şifresi artık kabul edilmiyor)."
echo "Token'ın yoksa önce şu adresten oluştur: https://github.com/settings/tokens/new"
echo "  -> 'repo' kutusunu işaretle, süre seç, oluştur, çıkan kodu kopyala."
echo ""

git push -u origin main

echo ""
echo "Bitti! Kodun şurada: https://github.com/$GH_USER/engelli-is-ilanlari"
echo "Şimdi Render'a geçebiliriz."
