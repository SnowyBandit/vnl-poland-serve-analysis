-- Poland serve analysis, 2025 VNL Finals (T-SQL, SQL Server)
-- Input: serves_clean.csv, written by serve_analysis.py (11 columns, header row).
--
-- Status: the table design and every SELECT were first tested by running equivalent
-- SQLite versions on the same data, then run on SQL Server Express, where the
-- aggregation results match the report.

-- ---------------------------------------------------------------------------
-- 1. Schema: three lookup tables plus the Serve fact table
-- ---------------------------------------------------------------------------
CREATE TABLE dbo.ServeType (
    ServeType   VARCHAR(20)  NOT NULL PRIMARY KEY,
    Definition  VARCHAR(200) NULL            -- add your own coding definition
);

CREATE TABLE dbo.ServiceOutcome (
    ServiceOutcome VARCHAR(20) NOT NULL PRIMARY KEY,
    IsAce          BIT         NOT NULL,
    IsError        BIT         NOT NULL      -- service errors: net and out
);

CREATE TABLE dbo.ReceptionGrade (
    ReceptionQuality VARCHAR(20)  NOT NULL PRIMARY KEY,
    SortOrder        TINYINT      NOT NULL,
    IsGrade          BIT          NOT NULL,  -- 0 for 'No Reception' (aces and errors, not a grade)
    Description      VARCHAR(200) NULL
);

CREATE TABLE dbo.Serve (
    ServeNumber      INT          NOT NULL PRIMARY KEY,
    Opposition       VARCHAR(20)  NOT NULL,
    ServeType        VARCHAR(20)  NOT NULL REFERENCES dbo.ServeType (ServeType),
    TargetZone       TINYINT      NOT NULL CHECK (TargetZone BETWEEN 1 AND 6),
    PlayerNo         INT          NOT NULL,
    ServiceOutcome   VARCHAR(20)  NOT NULL REFERENCES dbo.ServiceOutcome (ServiceOutcome),
    ReceptionQuality VARCHAR(20)  NOT NULL REFERENCES dbo.ReceptionGrade (ReceptionQuality),
    OppScore         INT          NOT NULL,
    PolandScore      INT          NOT NULL,
    ServeResult      VARCHAR(20)  NOT NULL CHECK (ServeResult IN ('Break Point', 'Side Out')),
    Notes            VARCHAR(200) NULL
);

-- Data dictionary (queryable documentation of every column)
CREATE TABLE dbo.DataDictionary (
    TableName   VARCHAR(30)  NOT NULL,
    ColumnName  VARCHAR(30)  NOT NULL,
    Description VARCHAR(300) NOT NULL,
    PRIMARY KEY (TableName, ColumnName)
);

INSERT INTO dbo.ServeType (ServeType) VALUES
    ('Topspin'), ('Float'), ('Hybrid'), ('Reverse Hybrid');

INSERT INTO dbo.ServiceOutcome (ServiceOutcome, IsAce, IsError) VALUES
    ('Ace', 1, 0), ('Net', 0, 1), ('Out', 0, 1),
    ('Tape', 0, 0), ('In-Play', 0, 0), ('Overpass', 0, 0);

INSERT INTO dbo.ReceptionGrade (ReceptionQuality, SortOrder, IsGrade, Description) VALUES
    ('Excellent', 1, 1, NULL),
    ('Good', 2, 1, NULL),
    ('Poor', 3, 1, NULL),
    ('No Reception', 4, 0, 'Aces, net errors and out errors: no reception took place');

INSERT INTO dbo.DataDictionary (TableName, ColumnName, Description) VALUES
    ('Serve', 'ServeNumber',      'Sequence number of the Poland serve, 1 to 225 across the three matches'),
    ('Serve', 'Opposition',       'Opponent in the match: Japan, Brazil or Italy'),
    ('Serve', 'ServeType',        'Serve type as coded: Topspin, Float or Hybrid'),
    ('Serve', 'TargetZone',       'Target zone of the serve, 1 to 6'),
    ('Serve', 'PlayerNo',         'Shirt number of the server'),
    ('Serve', 'ServiceOutcome',   'What happened to the serve: Ace, Net, Out, Tape, In-Play or Overpass'),
    ('Serve', 'ReceptionQuality', 'Reception grade after the serve: Excellent, Good, Poor, or No Reception'),
    ('Serve', 'OppScore',         'Opposition score in the set at the end of the point'),
    ('Serve', 'PolandScore',      'Poland score in the set at the end of the point'),
    ('Serve', 'ServeResult',      'Break Point = Poland won the rally; Side Out = the receiving team won it'),
    ('Serve', 'Notes',            'Free-text notes such as timeouts and set results');
GO

BULK INSERT dbo.Serve
FROM 'C:\path\to\serves_clean.csv'   -- change to the real path
WITH (FORMAT = 'CSV', FIRSTROW = 2, FIELDTERMINATOR = ',',
      ROWTERMINATOR = '0x0a', CODEPAGE = '65001', KEEPNULLS);
GO

-- BreakPoint = 1 when Poland won the rally, 0 for a side-out
CREATE VIEW dbo.vServe AS
SELECT *, CASE WHEN ServeResult = 'Break Point' THEN 1 ELSE 0 END AS BreakPoint
FROM dbo.Serve;
GO

-- ---------------------------------------------------------------------------
-- 2. Aggregation
-- ---------------------------------------------------------------------------
-- Overall
SELECT COUNT(*) AS Serves, SUM(BreakPoint) AS BreakPoints,
       ROUND(100.0 * AVG(1.0 * BreakPoint), 1) AS BreakPointPct
FROM dbo.vServe;

-- By reception quality (join to the lookup for display order and the grade flag)
SELECT r.ReceptionQuality, r.IsGrade, COUNT(*) AS Serves, SUM(s.BreakPoint) AS BreakPoints,
       ROUND(100.0 * AVG(1.0 * s.BreakPoint), 1) AS BreakPointPct
FROM dbo.vServe AS s
JOIN dbo.ReceptionGrade AS r ON r.ReceptionQuality = s.ReceptionQuality
GROUP BY r.ReceptionQuality, r.IsGrade, r.SortOrder
ORDER BY r.SortOrder;

-- By serve type
SELECT t.ServeType, COUNT(*) AS Serves, SUM(s.BreakPoint) AS BreakPoints,
       ROUND(100.0 * AVG(1.0 * s.BreakPoint), 1) AS BreakPointPct
FROM dbo.vServe AS s
JOIN dbo.ServeType AS t ON t.ServeType = s.ServeType
GROUP BY t.ServeType
ORDER BY t.ServeType;

-- By target zone (zones 2, 3 and 4 have one serve each)
SELECT TargetZone, COUNT(*) AS Serves, SUM(BreakPoint) AS BreakPoints,
       ROUND(100.0 * AVG(1.0 * BreakPoint), 1) AS BreakPointPct
FROM dbo.vServe
GROUP BY TargetZone
ORDER BY TargetZone;

-- By server, with the number of serve types each server used
SELECT PlayerNo, COUNT(*) AS Serves, COUNT(DISTINCT ServeType) AS ServeTypesUsed,
       SUM(BreakPoint) AS BreakPoints,
       ROUND(100.0 * AVG(1.0 * BreakPoint), 1) AS BreakPointPct
FROM dbo.vServe
GROUP BY PlayerNo
ORDER BY Serves DESC;

-- Aces and service errors (flags come from the lookup)
SELECT SUM(CAST(o.IsAce AS INT))   AS Aces,
       SUM(CAST(o.IsError AS INT)) AS ServiceErrors,
       COUNT(*)                    AS Serves
FROM dbo.Serve AS s
JOIN dbo.ServiceOutcome AS o ON o.ServiceOutcome = s.ServiceOutcome;

-- ---------------------------------------------------------------------------
-- 3. Validation (every count should be 0)
-- ---------------------------------------------------------------------------
-- Required columns are NOT NULL, labels are enforced by foreign keys and CHECK
-- constraints, so these queries test what the constraints cannot.
SELECT
    COUNT(*) - MAX(ServeNumber) AS GapsInServeNumbers,
    (SELECT COUNT(*)
     FROM dbo.Serve AS s
     JOIN dbo.ServiceOutcome AS o ON o.ServiceOutcome = s.ServiceOutcome
     WHERE o.IsError = 1 AND s.ServeResult <> 'Side Out')   AS ErrorNotCodedSideOut,
    (SELECT COUNT(*)
     FROM dbo.Serve AS s
     JOIN dbo.ServiceOutcome AS o ON o.ServiceOutcome = s.ServiceOutcome
     WHERE o.IsAce = 1 AND s.ServeResult <> 'Break Point')  AS AceNotCodedBreakPoint
FROM dbo.Serve;
