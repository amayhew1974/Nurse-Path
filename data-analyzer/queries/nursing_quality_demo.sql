-- Demo version of nursing_quality_sqlserver.sql for the bundled SQLite sample database.
-- Same output columns; SQLite has no dbo schema, CAST(... AS date) or DATEFROMPARTS,
-- and the demo data is a fixed 24 months, so there is no date filter.

WITH events AS (
    SELECT
        e.UnitID,
        e.EventDate                                                   AS EventDay,
        SUM(CASE WHEN e.EventType = 'Fall' THEN 1 ELSE 0 END)                         AS Falls,
        SUM(CASE WHEN e.EventType = 'Fall' AND e.HarmLevel <> 'No Harm' THEN 1 ELSE 0 END) AS FallsWithInjury,
        SUM(CASE WHEN e.EventType = 'Pressure Injury' THEN 1 ELSE 0 END)              AS PressureInjuries,
        SUM(CASE WHEN e.EventType = 'CLABSI' THEN 1 ELSE 0 END)                       AS Clabsi,
        SUM(CASE WHEN e.EventType = 'CAUTI' THEN 1 ELSE 0 END)                        AS Cauti,
        SUM(CASE WHEN e.EventType = 'Medication Error' THEN 1 ELSE 0 END)             AS MedicationErrors
    FROM QualityEvents AS e
    GROUP BY e.UnitID, e.EventDate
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
FROM DailyCensus AS c
JOIN Units AS u
    ON u.UnitID = c.UnitID
LEFT JOIN events AS ev
    ON ev.UnitID = c.UnitID
   AND ev.EventDay = c.CensusDate
