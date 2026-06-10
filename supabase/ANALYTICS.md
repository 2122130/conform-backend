# Conform 経営 BI — Stripe × 本番 DB

**方針:** Supabase（Postgres）を「正」の管理 DB にし、Stripe は Webhook で同期。グラフは Metabase または Supabase ダッシュボード。

```
LP 登録 ──► waitlist_signups ──┐
                               ├──► SQL Views ──► Metabase / 経営ダッシュボード
Stripe 決済 ── webhook ──► payments ──┘
```

BigQuery は **100名超・有料ユーザーが増えてから** で十分です。

---

## 1. DB セットアップ（1回）

Supabase SQL Editor で順に実行:

1. `schema.sql`
2. `waitlist_admin.sql`
3. **`analytics.sql`** ← 決済テーブル + 管理用ビュー

---

## 2. 見える化できる指標

| ビュー | 内容 |
|--------|------|
| `v_management_summary` | 登録数・残枠・7日/24h 登録・売上・転換率 |
| `v_signups_daily` | 日別登録数 |
| `v_signups_by_hour` | 時間帯別（いつ申し込むか） |
| `v_signups_by_source` | 流入元 × プラン |
| `v_revenue_daily` | 日別売上（円） |
| `v_funnel` | 登録 → 課金ファネル |
| `v_weekly_trends` | 週次 登録 + 売上 |

Supabase → **Table Editor** でビュー名を検索するか、SQL Editor:

```sql
select * from v_management_summary;
select * from v_signups_daily limit 30;
```

---

## 3. Stripe 連携

### 環境変数（Conform バックエンド）

```env
STRIPE_SECRET_KEY=sk_live_...
STRIPE_WEBHOOK_SECRET=whsec_...
STRIPE_PRICE_ID=price_...   # ファウンダーズ ¥5,000/年
SUPABASE_URL=...
SUPABASE_KEY=...            # service_role
```

### Webhook エンドポイント

本番 API URL + `/api/billing/webhook`

Stripe Dashboard → Developers → Webhooks → Add endpoint:

- Events: `checkout.session.completed`, `invoice.paid`
- URL: `https://YOUR-API/api/billing/webhook`

### データの流れ

1. ユーザーが Checkout 完了
2. Stripe → Webhook → `stripe_events`（監査）+ `payments`（売上）
3. 同じメールの `waitlist_signups.status` → `paid`

---

## 4. BI ツール選び

| 段階 | ツール | 理由 |
|------|--------|------|
| **今（β・100名）** | **Metabase Cloud（無料）** | Supabase に直接接続、グラフが簡単 |
| 同上 | Supabase Dashboard | SQL ビューをその場で確認 |
| LP 行動 | GA4 | ページ閲覧・CTA クリック |
| **将来（本格）** | BigQuery + Looker Studio | Stripe Data Pipeline / Fivetran |

### Metabase 接続手順（推奨）

1. [metabase.com](https://www.metabase.com/) で無料アカウント
2. Add database → **PostgreSQL**
3. Supabase → Project Settings → Database → Connection string（URI）
4. 推奨ダッシュボード:
   - 折れ線: `v_signups_daily`（日別登録）
   - 棒: `v_signups_by_hour`（時間帯）
   - 数値: `v_management_summary`（KPI カード）
   - 折れ線: `v_revenue_daily`（売上）

**注意:** Metabase 用 DB ユーザーは **読み取り専用** を推奨（Supabase で read-only role を作成）。

---

## 5. GA4 / BigQuery（後から）

| やりたいこと | 今 | 後 |
|-------------|-----|-----|
| 何人登録したか | Supabase `waitlist_signups` | 同左 |
| いつ・時間帯 | `v_signups_by_hour` | + GA4 時間帯 |
| いくら売れたか | `payments` + Stripe Dashboard | BigQuery で Stripe + GA 統合 |
| LP のどこで離脱 | — | GA4 イベント |

GA4 は LP にタグ1本。BigQuery は月次売上分析が必要になってから。

---

## 6. ローカル確認

```powershell
cd c:\Conform\backend
python scripts/check_waitlist_db.py
```

Webhook テスト（Stripe CLI）:

```bash
stripe listen --forward-to localhost:8000/api/billing/webhook
stripe trigger checkout.session.completed
```

---

## 7. セキュリティ

- `service_role` キーはサーバーだけ（Vercel env / Render env）
- Metabase には read-only DB ユーザー
- Stripe Webhook は `STRIPE_WEBHOOK_SECRET` で署名検証必須
