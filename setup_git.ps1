# Conform Backend - Git セットアップ & GitHub Push
Set-Location "C:\Conform\backend"

# Git設定
git config user.email "ky523417@gmail.com"
git config user.name "yaka"

# 初期化
git init
git branch -M main

# 変更をステージ
git add .
git commit -m "feat: initial commit - filler_cut, trim, video info API"

# GitHub に接続してpush
git remote add origin https://github.com/2122130/conform-backend.git
git push -u origin main

Write-Host ""
Write-Host "===================================="
Write-Host "Push完了！"
Write-Host "https://github.com/2122130/conform-backend"
Write-Host "===================================="
Read-Host "Enterで閉じる"
