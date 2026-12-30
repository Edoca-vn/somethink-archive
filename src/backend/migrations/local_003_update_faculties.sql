-- Migration 003: replace faculty list with correct 8 faculties, add sort_order

-- Step 1: Add sort_order column
ALTER TABLE faculties ADD COLUMN IF NOT EXISTS sort_order INTEGER NOT NULL DEFAULT 99;

-- Step 2: Move courses from tin-hoc (CNTT) and co-hoc into toan-co-tin
UPDATE courses SET faculty_id = 'toan-co-tin' WHERE faculty_id IN ('tin-hoc', 'co-hoc');

-- Step 3: Remove old faculties
DELETE FROM faculties WHERE id IN ('co-hoc', 'tin-hoc');

-- Step 4: Update the 4 existing faculties (correct names + sort_order)
UPDATE faculties SET name = 'Toán - Cơ - Tin học', short_name = 'Toán - Cơ - Tin', sort_order = 1 WHERE id = 'toan-co-tin';
UPDATE faculties SET name = 'Vật lí',               short_name = 'Vật lí',           sort_order = 2 WHERE id = 'vat-ly';
UPDATE faculties SET name = 'Hóa học',              short_name = 'Hóa học',           sort_order = 3 WHERE id = 'hoa-hoc';
UPDATE faculties SET name = 'Sinh học',             short_name = 'Sinh học',          sort_order = 4 WHERE id = 'sinh-hoc';

-- Step 5: Insert 4 new faculties (ON CONFLICT DO NOTHING: seed may have inserted these already)
INSERT INTO faculties (id, name, short_name, icon, sort_order) VALUES
  ('dia-li',    'Địa lí',                                    'Địa lí',         '🗺', 5),
  ('dia-chat',  'Địa chất',                                  'Địa chất',       '🪨', 6),
  ('moi-truong','Môi trường',                                'Môi trường',     '🌿', 7),
  ('kttv-hd',   'Khí tượng, Thủy văn và Hải dương học',     'KT - TV - HĐ',   '🌊', 8)
ON CONFLICT (id) DO NOTHING;
