CREATE TABLE IF NOT EXISTS inbox_items (
	id TEXT PRIMARY KEY,
	url TEXT NOT NULL,
	platform TEXT NOT NULL DEFAULT 'other',
	media_id TEXT,
	target_agent TEXT NOT NULL DEFAULT 'all',
	intent TEXT NOT NULL DEFAULT 'apply',
	note TEXT NOT NULL DEFAULT '',
	source TEXT NOT NULL DEFAULT 'phone',
	status TEXT NOT NULL DEFAULT 'unread',
	uploader TEXT NOT NULL DEFAULT '',
	caption TEXT NOT NULL DEFAULT '',
	summary TEXT NOT NULL DEFAULT '',
	key_points TEXT NOT NULL DEFAULT '',
	project_applicability TEXT NOT NULL DEFAULT '',
	extracted_resources TEXT NOT NULL DEFAULT '{}',
	tags TEXT NOT NULL DEFAULT '',
	starred INTEGER NOT NULL DEFAULT 0,
	collection TEXT NOT NULL DEFAULT '',
	created_at TEXT NOT NULL,
	updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_inbox_status_agent_created
	ON inbox_items (status, target_agent, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_inbox_platform_media
	ON inbox_items (platform, media_id);
