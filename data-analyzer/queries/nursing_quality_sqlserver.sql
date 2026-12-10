-- Patient care quality, one row per unit per day (SQL Server / T-SQL).
--
-- This assumes a typical layout. To use your own tables, change the names on the
-- RIGHT-hand side (table and column names); keep the [bracketed] names on the left,
-- because the report settings refer to them.
--
--   dbo.Units          UnitID, UnitName, UnitType, Facility
--   dbo.DailyCensus    UnitID, CensusDate, PatientDays, CentralLineDays, CatheterDays
--   dbo.QualityEvents  UnitID, EventDate, EventType, HarmLevel
--
-- Covers the last 24 complete months; change -24 to look further back.

WITH events AS (
    SELECT
        e.UnitID,
        CAST(e.EventDate AS date)                                                   AS EventDay,
        SUM(CASE WHEN e.EventType = 'Fall' THEN 1 ELSE 0 END)                         AS Falls,
        SUM(CASE WHEN e.EventType = 'Fall' AND e.HarmLevel <> 'No Harm' THEN 1 ELSE 0 END) AS FallsWithInjury,
        SUM(CASE WHEN e.EventType = 'Pressure Injury' THEN 1 ELSE 0 END)              AS PressureInjuries,
        SUM(CASE WHEN e.EventType = 'CLABSI' THEN 1 ELSE 0 END)                       AS Clabsi,
        SUM(CASE WHEN e.EventType = 'CAUTI' THEN 1 ELSE 0 END)                        AS Cauti,
        SUM(CASE WHEN e.EventType = 'Medication Error' THEN 1 ELSE 0 END)             AS MedicationErrors
    FROM dbo.QualityEvents AS e
    GROUP BY e.UnitID, CAST(e.EventDate AS date)
)
SELECT
    u.UnitName                       AS [Unit],
    u.UnitType                       AS [Unit Type],
    u.Facility                       AS [Facility],
    c.CensusDate                     AS [Census Date],
    c.PatientDays                    AS [Patient Days],
    c.CentralLineDays                AS [Central Line Days],
    c.CatheterDays                   AS [Catheter Days],
    COALESCE(ev.Falls, 0)            AS [Falls],
    COALESCE(ev.FallsWithInjury, 0)  AS [Falls With Injury],
    COALESCE(ev.PressureInjuries, 0) AS [Pressure Injuries],
    COALESCE(ev.Clabsi, 0)           AS [CLABSI],
    COALESCE(ev.Cauti, 0)            AS [CAUTI],
    COALESCE(ev.MedicationErrors, 0) AS [Medication Errors]
FROM dbo.DailyCensus AS c
JOIN dbo.Units AS u
    ON u.UnitID = c.UnitID
LEFT JOIN events AS ev
    ON ev.UnitID = c.UnitID
   AND ev.EventDay = CAST(c.CensusDate AS date)
WHERE c.CensusDate >= DATEADD(MONTH, -24, DATEFROMPARTS(YEAR(GETDATE()), MONTH(GETDATE()), 1))
  AND c.CensusDate <  DATEFROMPARTS(YEAR(GETDATE()), MONTH(GETDATE()), 1)
