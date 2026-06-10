# Supabase セットアップ（ウェイトリスト）

## 1. プロジェクト作成

1. [Supabase](https://supabase.com/) でプロジェクトを作成
2. **Project Settings → API** を開く
3. 以下を控える:
   - **Project URL** … `https://xxxx.supabase.co`（`/rest/v1/` は付けない）
   - **service_role key** … バックエンド専用（公開しない）

## 2. テーブル作成

Supabase ダッシュボード → **SQL Editor** → New query

`backend/supabase/schema.sql` の内容を貼り付けて **Run**。

ウェイトリスト用テーブル `waitlist_signups`:

| カラム | 型 | 説明 |
|--------|-----|------|
| id | uuid | 自動生成 |
| email | text | ユニーク |
| source | text | 登録元（例: `lp`） |
| created_at | timestamptz | 登録日時 |

## 3. バックエンド環境変数

`backend/.env` に設定:

```env
SUPABASE_URL=https://xxxx.supabase.co
SUPABASE_KEY=eyJ...service_role...
WAITLIST_MAX=100
CORS_ORIGINS=http://localhost:3000,https://frontend-chi-three-77.vercel.app
```

## 4. 接続確認

```bash
cd backend
python scripts/check_waitlist_db.py
```

## 5. 登録者の確認

Supabase → **Table Editor** → `waitlist_signups`

CSV エクスポートや件数確認はここで行えます。

## 6. 100名限定 vs 全員1年 — 運用の切り替え

| 方針 | 設定 |
|------|------|
| **100名で締め切る（現状）** | `WAITLIST_MAX=100`（デフォルト）。101人目は「定員に達しました」 |
| **登録者全員に1年提供** | `WAITLIST_MAX=9999` など大きな値に変更。Supabase で全員 `status=paid` を手動更新 |
| **課金できた人だけ active** | `waitlist_admin.sql` 実行後、`status` 列で管理（registered → paid → active） |

追加カラム用 SQL: `backend/supabase/waitlist_admin.sql`

## 7. LP（Vercel）との接続

ConformLP の Vercel 環境変数:

```
NEXT_PUBLIC_API_URL=https://（本番バックエンドURL）
```

バックエンドの `CORS_ORIGINS` に LP の URL を含める:

```
CORS_ORIGINS=http://localhost:3000,https://frontend-chi-three-77.vercel.app
```

ローカル開発: `ConformLP/frontend/.env.local` に `NEXT_PUBLIC_API_URL=http://localhost:8000`
