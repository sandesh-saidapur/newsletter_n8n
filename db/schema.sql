-- Pit Wall Digest schema. Safe to run more than once.

CREATE TABLE IF NOT EXISTS sources (
    name     text PRIMARY KEY,
    category text NOT NULL,
    url      text NOT NULL,
    enabled  boolean NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS runs (
    id           serial PRIMARY KEY,
    started_at   timestamptz NOT NULL DEFAULT now(),
    finished_at  timestamptz,
    new_items    integer NOT NULL DEFAULT 0,
    failed_feeds jsonb NOT NULL DEFAULT '[]',
    tokens       integer NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS items (
    id              serial PRIMARY KEY,
    url             text NOT NULL UNIQUE,   -- normalised link: the duplicate key
    title           text NOT NULL,
    content         text NOT NULL DEFAULT '',
    source          text NOT NULL,
    published_at    timestamptz,
    first_seen      timestamptz NOT NULL DEFAULT now(),
    run_id          integer REFERENCES runs(id),
    relevance       integer CHECK (relevance BETWEEN 0 AND 10),
    novelty         integer CHECK (novelty BETWEEN 0 AND 10),
    score_reason    text,
    scored_run_id   integer REFERENCES runs(id),
    human_pick      boolean                 -- your label, for the ranking evaluation
);

CREATE TABLE IF NOT EXISTS issues (
    id                   serial PRIMARY KEY,
    run_id               integer NOT NULL REFERENCES runs(id),
    created_at           timestamptz NOT NULL DEFAULT now(),
    status               text NOT NULL DEFAULT 'pending'
                         CHECK (status IN ('pending', 'approved', 'rejected')),
    draft                text NOT NULL,     -- after the fact check
    draft_unchecked      text NOT NULL,     -- before the fact check
    approved_text        text,              -- what you approved, with your edits
    decided_at           timestamptz,
    -- your own audit, for the accuracy evaluation
    human_unsupported_unchecked integer CHECK (human_unsupported_unchecked >= 0),
    human_unsupported_checked   integer CHECK (human_unsupported_checked >= 0)
);

CREATE TABLE IF NOT EXISTS issue_items (
    issue_id        integer NOT NULL REFERENCES issues(id) ON DELETE CASCADE,
    item_id         integer NOT NULL REFERENCES items(id),
    position        integer NOT NULL,
    summary         text NOT NULL,
    summary_checked text NOT NULL,
    unsupported     jsonb NOT NULL DEFAULT '[]',
    checked         boolean NOT NULL DEFAULT false,
    source_text     text NOT NULL,
    PRIMARY KEY (issue_id, item_id)
);

-- What counts as this week's news. Research and releases are rarer, so they stay longer.
CREATE OR REPLACE VIEW recent_items AS
SELECT i.* FROM items i LEFT JOIN sources s ON s.name = i.source
WHERE coalesce(i.published_at, i.first_seen) >
      now() - CASE WHEN s.category IN ('research', 'tools') THEN interval '35 days' ELSE interval '8 days' END;

-- The ten sources. Edit this table to change what gets collected.
INSERT INTO sources (name, category, url) VALUES
    ('Racecar Engineering', 'tech', 'https://www.racecar-engineering.com/feed/'),
    ('PMW Magazine', 'tech', 'https://www.pmw-magazine.com/feed'),
    ('Motorsport.com F1', 'news', 'https://www.motorsport.com/rss/f1/news/'),
    ('The Race', 'news', 'https://www.the-race.com/rss/'),
    ('FIA News', 'governing body', 'https://www.fia.com/rss/news'),
    ('Bing News: motorsport AI', 'news search', 'https://www.bing.com/news/search?q=motorsport+artificial+intelligence&format=rss'),
    ('Bing News: F1 team data partners', 'teams', 'https://www.bing.com/news/search?q=Formula+1+team+AI+data+partnership&format=rss'),
    ('arXiv motorsport', 'research', 'https://export.arxiv.org/api/query?search_query=all:motorsport+OR+all:%22Formula+One%22+OR+all:%22race+strategy%22&sortBy=submittedDate&sortOrder=descending&max_results=30'),
    ('FastF1 releases', 'tools', 'https://github.com/theOehrly/Fast-F1/releases.atom'),
    ('OpenF1 releases', 'tools', 'https://github.com/br-g/openf1/releases.atom')
ON CONFLICT (name) DO NOTHING;
