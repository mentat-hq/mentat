-- Made-up factory data: every value below comes from the row number.
CREATE DATABASE FabDemo COLLATE Latin1_General_100_CI_AS;
GO
USE FabDemo;
CREATE TABLE lots (id int PRIMARY KEY, big bigint NULL, dose decimal(18,6) NULL, yield float NULL, made date NULL,
  stamp datetime2(7) NULL, shift time(7) NULL, note nvarchar(60) NULL, ok bit NULL);
WITH n AS (SELECT value AS i FROM GENERATE_SERIES(1, 1000000))
INSERT lots SELECT i,
  IIF(i % 11 = 0, NULL, (CAST(i AS bigint) * 9007199254741 - 4503599627370496) * IIF(i % 2 = 0, 1, -1)),
  IIF(i % 13 = 0, NULL, CAST(i AS decimal(18,6)) * 123456.789012 - 5),
  IIF(i % 17 = 0, NULL, SQRT(CAST(i AS float)) / 3 - 100),
  IIF(i % 19 = 0, NULL, DATEADD(day, i % 60000, '1900-01-01')),
  IIF(i % 23 = 0, NULL, DATEADD(ns, (i % 10000000) * 100, DATEADD(second, i * 37, CAST('1990-02-28' AS datetime2(7))))),
  IIF(i % 29 = 0, NULL, DATEADD(ns, (i % 9999999) * 100, DATEADD(second, i % 86400, CAST('00:00' AS time(7))))),
  CASE i % 9 WHEN 0 THEN NULL WHEN 1 THEN N'' WHEN 2 THEN N'NULL' WHEN 3 THEN N'Prüfgerät ' + CAST(i AS nvarchar(9))
    WHEN 4 THEN N'晶圆批次 ' + CAST(i AS nvarchar(9)) WHEN 5 THEN N'वेफर' + NCHAR(9) + N'\N' + NCHAR(10) + N'x'
    WHEN 6 THEN N'😀 ок' + NCHAR(13) + NCHAR(10) WHEN 7 THEN N' trailing ' ELSE N'\t "a",''b''' END,
  IIF(i % 31 = 0, NULL, i % 2)
FROM n;
GO
