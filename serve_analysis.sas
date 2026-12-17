/* Poland serve analysis, 2025 VNL Finals - SAS version.
   STATUS: NOT RUN. Written to mirror serve_analysis.py and serve_model.py.
   Run it, then compare with the Python output before describing it as a replication.
   Input: serves_clean.csv (written by serve_analysis.py).

   Python reference values to compare against (zones 1, 5, 6; n = 222):
     zone only:           zone 1 vs 6 OR 1.90, 95% CI 0.98-3.66, p = 0.057 (n = 222 serves)
     zone + serve type:   zone 1 vs 6 OR 2.06 (1.04-4.09), zone 5 vs 6 OR 1.56 (0.82-2.99),
                          Float vs Topspin 0.92 (0.44-1.92), Hybrid vs Topspin 1.89 (0.82-4.36),
                          log-likelihood -148.82, AIC 307.65
     zone + server:       zone 1 vs 6 OR 2.34 (1.13-4.83), zone 5 vs 6 OR 1.50 (0.76-2.97),
                          log-likelihood -147.54, AIC 315.09
   Small differences are expected for the goodness-of-fit test: SAS LACKFIT is the
   Hosmer-Lemeshow test, Python reports a Pearson test over covariate patterns. */

proc import datafile="serves_clean.csv" out=serves dbms=csv replace;
    getnames=yes;
    guessingrows=max;
run;

data serves;
    set serves;
    bp = (serve_result = "Break Point");
run;

/* Break point rate by reception quality and serve type, with chi-square tests */
proc freq data=serves;
    tables reception_quality*bp / chisq nocol nopercent;
    tables serve_type*bp        / chisq nocol nopercent;
run;

/* Zones 1, 5 and 6 only (zones 2, 3 and 4 have one serve each) */
data zones;
    set serves;
    where target_zone in (1, 5, 6);
run;

proc freq data=zones;
    tables target_zone*bp / chisq nocol nopercent;
run;

/* Servers with fewer than 15 serves are pooled as "Other" */
proc sql;
    create table model_data as
    select a.*,
           case when b.n >= 15 then cats("P", a.player_no) else "Other" end
               as server length=8
    from zones as a
    left join (select player_no, count(*) as n from zones group by player_no) as b
        on a.player_no = b.player_no;
quit;

/* Model 1: zone only, zone 6 as reference */
proc logistic data=model_data;
    class target_zone(ref="6") / param=ref;
    model bp(event="1") = target_zone / clodds=wald;
run;

/* Model 2: zone + serve type (Topspin as reference).
   LACKFIT = Hosmer-Lemeshow test, INFLUENCE = leverage and Cook's-type diagnostics. */
proc logistic data=model_data;
    class target_zone(ref="6") serve_type(ref="Topspin") / param=ref;
    model bp(event="1") = target_zone serve_type / clodds=wald lackfit influence;
run;

/* Model 3: zone + server (P35 as reference).
   Serve type is not added: it is almost fully determined by the server. */
proc logistic data=model_data;
    class target_zone(ref="6") server(ref="P35") / param=ref;
    model bp(event="1") = target_zone server / clodds=wald lackfit influence;
run;
