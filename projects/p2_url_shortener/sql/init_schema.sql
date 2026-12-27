-- =============================================================================
-- 项目 2（P2-mini-url-shortener）v0.1.0 短链映射核心表结构与索引
-- 路径：projects/p2_url_shortener/sql/init_schema.sql
-- =============================================================================

CREATE TABLE IF NOT EXISTS short_links (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    short_code   VARCHAR(16)  NOT NULL UNIQUE,
    original_url TEXT         NOT NULL,
    url_hash     CHAR(64)     NOT NULL,          -- SHA-256 哈希，用于 O(log N) 防重复生成！
    is_active    BOOLEAN      NOT NULL DEFAULT TRUE,
    expires_at   TIMESTAMPTZ  NULL,              -- NULL 表示永不过期
    click_count  BIGINT       NOT NULL DEFAULT 0 CHECK (click_count >= 0),
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- 为防重复生成（按长链接哈希快速反查未过期的有效短码）建立部分索引（串联 M04-L03！）
CREATE INDEX IF NOT EXISTS idx_short_links_active_url_hash
    ON short_links (url_hash)
    WHERE is_active = TRUE;
