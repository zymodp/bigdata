# Batch Analysis Summary

- Generated at: 2026-04-22T08:06:16
- Input path: `hdfs://namenode:9000/E-commerceCustomerBehavior-Sheet1.csv`
- Total rows processed: 348
- At-risk customers found: 116
- KMeans silhouette score: 0.9407
- Satisfaction prediction accuracy: 0.9811

## Files

- `customer_segmentation.csv`: membership, age group, city level segmentation summary
- `city_summary.csv`: city-level spend and purchase totals
- `at_risk_customers.csv`: customers inactive for more than 30 days and unsatisfied
- `cluster_distribution.csv`: number of rows in each KMeans cluster
- `cluster_assignments.csv`: cluster assignment for each row
- `prediction_results.csv`: predicted vs actual satisfaction labels
- `prediction_confusion_matrix.csv`: grouped prediction/actual counts
