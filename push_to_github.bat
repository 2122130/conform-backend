@echo off
echo .gitIgnoreを作成中...
cd /d C:\Conform\backend
(
echo .env
echo __pycache__/
echo *.pyc
echo *.pyo
echo .venv/
echo venv/
echo *.egg-info/
echo dist/
echo build/
echo .DS_Store
echo uploads/
echo outputs/
echo *.log
) > .gitignore
echo .gitIgnore作成完了
echo.
echo .gitフォルダを削除中...
attrib -r -h -s .git /s /d 2>nul
rmdir /s /q .git 2>nul
echo git初期化中...
git init
git config user.email "ky523417@gmail.com"
git config user.name "yaka"
git branch -M main
echo ファイルを追加中（.envは除外）...
git add .
echo.
git status
echo.
echo コミット中...
git commit -m "feat: initial commit"
echo GitHubにpush中...
git remote add origin https://github.com/2122130/conform-backend.git
git push -u origin main
if errorlevel 1 (
  echo.
  echo [エラー] push失敗しました
) else (
  echo.
  echo [成功] GitHubにアップロードされました！
)
pause
