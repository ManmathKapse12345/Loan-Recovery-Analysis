## Dataset Sampling Summary

**Source:** LendingClub loan data (2007–2018), full dataset = 2,260,701 rows, 151 columns

**Sampling approach:** Stratified sampling was used instead of random sampling because 
recovery-relevant loan statuses (delinquent, default, charged-off) make up only ~13.5% 
of the full population, and hardship/settlement flags are even rarer (0.037% and 1.5% 
respectively). Random sampling at 50K rows would have produced too few cases in these 
categories to support grouped analysis. All available hardship, default, and rare 
late-stage rows were retained; larger categories (Charged Off, Late 31-120, Fully Paid, 
Current) were sampled down to keep the dataset analyzable while preserving enough 
volume in each segment.

**Final sample:** 59,411 rows after deduplication (2.63% of the full dataset)
- Healthy loans (Fully Paid/Current): 20.2%
- Problem loans (Late/Default/Charged Off/Grace Period): 79.8%
- Hardship plan cases: 832 rows (100% of all hardship cases in the full dataset)
- Debt settlement cases: 8,886 rows
- Total recoveries captured in sample: $34,853,622.55
- Recovery rate on charged-off loans: 10.3%

**Why this matters:** This sample intentionally over-represents the population relevant 
to recovery analytics (delinquent/defaulted/settled loans) while retaining a healthy-loan 
baseline for comparison — mirroring the oversampling techniques used in real collections 
and credit-risk modeling, where the event of interest (default) is naturally rare. As a 
result, the sample flips the natural distribution (79.8% problem loans vs. 13.5% in the 
raw population) by design, to ensure statistically usable volume in every DPD bucket, 
grade, and recovery-channel segment analyzed downstream.