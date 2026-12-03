CREATE TABLE visits (id TEXT PRIMARY KEY, day TEXT NOT NULL, goal TEXT);
--> statement-breakpoint
CREATE TABLE openings (visit TEXT NOT NULL REFERENCES visits(id), page TEXT NOT NULL, PRIMARY KEY (visit, page));
