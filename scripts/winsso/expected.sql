-- What the server itself says about the table. check.py works the same numbers out from the text that arrived.
SET NOCOUNT ON;
SELECT 'rows', COUNT_BIG(*) FROM lots
UNION ALL SELECT 'id', SUM(CAST(id AS bigint)) FROM lots
SELECT 'nulls ' + c, x FROM (SELECT
  SUM(IIF(big IS NULL,1,0)) big, SUM(IIF(dose IS NULL,1,0)) dose, SUM(IIF(yield IS NULL,1,0)) yield,
  SUM(IIF(made IS NULL,1,0)) made, SUM(IIF(stamp IS NULL,1,0)) stamp, SUM(IIF(shift IS NULL,1,0)) shift,
  SUM(IIF(note IS NULL,1,0)) note, SUM(IIF(ok IS NULL,1,0)) ok FROM lots) a
  UNPIVOT (x FOR c IN (big, dose, yield, made, stamp, shift, note, ok)) u;
SELECT 'big', SUM(CAST(big AS decimal(38,0))) FROM lots;
SELECT 'dose', SUM(CAST(dose AS decimal(38,6))) FROM lots;
SELECT 'dose by id', SUM(CAST(id AS decimal(10,0)) * dose) FROM lots;
SELECT 'yield bits', SUM(CAST(CAST(CAST(yield AS binary(8)) AS bigint) AS decimal(38,0))) FROM lots;
SELECT 'made days', SUM(CAST(DATEDIFF(day, '1900-01-01', made) AS bigint)) FROM lots;
SELECT 'stamp ticks', SUM(CAST(DATEDIFF_BIG(ns, '2000-01-01', stamp) / 100 AS decimal(38,0))) FROM lots;
SELECT 'shift ticks', SUM(CAST(DATEDIFF_BIG(ns, CAST('00:00' AS time(7)), shift) / 100 AS decimal(38,0))) FROM lots;
SELECT 'ok', SUM(CAST(ok AS bigint)) FROM lots;
-- each text tied to its own row, so two rows that swapped their texts are noticed as well
SELECT 'note hash', SUM(CAST(CAST(SUBSTRING(HASHBYTES('SHA2_256', CAST(id AS nvarchar(9)) + N'|' + note), 1, 7) AS bigint) AS decimal(38,0))) FROM lots;
