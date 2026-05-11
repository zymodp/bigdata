import os
from datetime import datetime

from pyspark.ml import Pipeline
from pyspark.ml.classification import LogisticRegression
from pyspark.ml.clustering import KMeans
from pyspark.ml.evaluation import ClusteringEvaluator, MulticlassClassificationEvaluator
from pyspark.ml.feature import IndexToString, StringIndexer, VectorAssembler
from pyspark.sql import SparkSession
from pyspark.sql.functions import avg, col, count, sum as spark_sum, when


INPUT_PATH = "hdfs://namenode:9000/E-commerceCustomerBehavior-Sheet1.csv"
OUTPUT_DIR = os.environ.get("BATCH_OUTPUT_DIR", "/opt/spark-results/batch_analysis")


def load_dataset(spark: SparkSession):
    df = spark.read.csv(INPUT_PATH, header=True, inferSchema=True)
    return df.na.drop()


def ensure_output_dir():
    os.makedirs(OUTPUT_DIR, exist_ok=True)


def save_dataframe(df, filename):
    df.toPandas().to_csv(os.path.join(OUTPUT_DIR, filename), index=False)


def run_segmentation(df):
    print("\n=== Customer Segmentation ===")
    segmented = df.withColumn(
        "Age Group",
        when(col("Age") < 35, "Under 35")
        .when((col("Age") >= 35) & (col("Age") <= 50), "Between 35-50")
        .otherwise("Over 50"),
    )

    segmentation_df = segmented.groupBy("Membership Type", "Age Group", "City").agg(
        avg("Total Spend").alias("avg_total_spend"),
        spark_sum("Items Purchased").alias("total_items_purchased"),
    ).orderBy("Membership Type", "Age Group", "City")
    segmentation_df.show(truncate=False)

    print("\n=== City Summary ===")
    city_summary_df = segmented.groupBy("City").agg(
        avg("Total Spend").alias("avg_total_spend"),
        spark_sum("Items Purchased").alias("total_items_purchased"),
    ).orderBy("City")
    city_summary_df.show(truncate=False)

    print("\n=== Customers At Risk ===")
    at_risk = df.filter(
        (col("Days Since Last Purchase") > 30)
        & (col("Satisfaction Level") == "Unsatisfied")
    )
    at_risk.show(truncate=False)
    save_dataframe(segmentation_df, "customer_segmentation.csv")
    save_dataframe(city_summary_df, "city_summary.csv")
    save_dataframe(at_risk.orderBy("Customer ID"), "at_risk_customers.csv")
    return segmentation_df, city_summary_df, at_risk


def run_clustering(df):
    print("\n=== KMeans Clustering ===")
    membership_indexer = StringIndexer(
        inputCol="Membership Type",
        outputCol="membership_type_index",
        handleInvalid="skip",
    )
    indexed = membership_indexer.fit(df).transform(df)

    features_df = indexed.select(
        "Membership Type",
        "Total Spend",
        "Items Purchased",
        "membership_type_index",
    )

    assembler = VectorAssembler(
        inputCols=["membership_type_index", "Total Spend", "Items Purchased"],
        outputCol="features",
    )
    model_input = assembler.transform(features_df)

    kmeans = KMeans(featuresCol="features", predictionCol="prediction", k=4, seed=42)
    predictions = kmeans.fit(model_input).transform(model_input)

    silhouette = ClusteringEvaluator().evaluate(predictions)
    print(f"Silhouette score: {silhouette:.4f}")

    cluster_distribution_df = predictions.groupBy("prediction").agg(
        count("*").alias("cluster_size")
    ).orderBy(
        "prediction"
    )
    cluster_distribution_df.show()

    cluster_assignments_df = predictions.select(
        "Membership Type",
        "Total Spend",
        "Items Purchased",
        "prediction",
    ).orderBy("prediction", "Membership Type", "Total Spend")
    save_dataframe(cluster_distribution_df, "cluster_distribution.csv")
    save_dataframe(cluster_assignments_df, "cluster_assignments.csv")
    return silhouette, cluster_distribution_df, cluster_assignments_df


def run_prediction(df):
    print("\n=== Satisfaction Prediction ===")
    working = df.drop("Customer ID")

    string_cols = [name for name, dtype in working.dtypes if dtype == "string"]
    feature_string_cols = [name for name in string_cols if name != "Satisfaction Level"]

    indexers = [
        StringIndexer(
            inputCol=name,
            outputCol=f"{name}_index",
            handleInvalid="skip",
        )
        for name in feature_string_cols
    ]
    label_indexer = StringIndexer(
        inputCol="Satisfaction Level",
        outputCol="label",
        handleInvalid="skip",
    )

    numeric_cols = [
        name
        for name, dtype in working.dtypes
        if dtype != "string" and name != "Customer ID"
    ]
    feature_cols = numeric_cols + [f"{name}_index" for name in feature_string_cols]

    assembler = VectorAssembler(inputCols=feature_cols, outputCol="features")
    logistic = LogisticRegression(
        featuresCol="features",
        labelCol="label",
        predictionCol="prediction",
        maxIter=50,
    )

    pipeline = Pipeline(stages=indexers + [label_indexer, assembler, logistic])
    train_df, test_df = working.randomSplit([0.8, 0.2], seed=42)
    model = pipeline.fit(train_df)
    predictions = model.transform(test_df)
    label_model = model.stages[len(indexers)]
    predictions = IndexToString(
        inputCol="label",
        outputCol="actual_satisfaction_level",
        labels=label_model.labels,
    ).transform(predictions)
    predictions = IndexToString(
        inputCol="prediction",
        outputCol="predicted_satisfaction_level",
        labels=label_model.labels,
    ).transform(predictions)

    evaluator = MulticlassClassificationEvaluator(
        labelCol="label",
        predictionCol="prediction",
        metricName="accuracy",
    )
    accuracy = evaluator.evaluate(predictions)
    print(f"Accuracy: {accuracy:.4f}")

    prediction_results_df = predictions.select(
        "prediction",
        "label",
        "actual_satisfaction_level",
        "predicted_satisfaction_level",
        "Membership Type",
        "Total Spend",
        "Items Purchased",
    ).orderBy("predicted_satisfaction_level", "Membership Type", "Total Spend")
    prediction_results_df.show(10, truncate=False)

    confusion_df = predictions.groupBy(
        "actual_satisfaction_level", "predicted_satisfaction_level"
    ).agg(count("*").alias("row_count")).orderBy(
        "actual_satisfaction_level", "predicted_satisfaction_level"
    )
    save_dataframe(prediction_results_df, "prediction_results.csv")
    save_dataframe(confusion_df, "prediction_confusion_matrix.csv")
    return accuracy, prediction_results_df, confusion_df


def write_summary(dataset_rows, at_risk_df, silhouette, accuracy):
    at_risk_count = at_risk_df.count()
    summary_path = os.path.join(OUTPUT_DIR, "summary.md")
    with open(summary_path, "w", encoding="utf-8") as f:
        f.write("# Batch Analysis Summary\n\n")
        f.write(f"- Generated at: {datetime.now().isoformat(timespec='seconds')}\n")
        f.write(f"- Input path: `{INPUT_PATH}`\n")
        f.write(f"- Total rows processed: {dataset_rows}\n")
        f.write(f"- At-risk customers found: {at_risk_count}\n")
        f.write(f"- KMeans silhouette score: {silhouette:.4f}\n")
        f.write(f"- Satisfaction prediction accuracy: {accuracy:.4f}\n\n")
        f.write("## Files\n\n")
        f.write("- `customer_segmentation.csv`: membership, age group, city level segmentation summary\n")
        f.write("- `city_summary.csv`: city-level spend and purchase totals\n")
        f.write("- `at_risk_customers.csv`: customers inactive for more than 30 days and unsatisfied\n")
        f.write("- `cluster_distribution.csv`: number of rows in each KMeans cluster\n")
        f.write("- `cluster_assignments.csv`: cluster assignment for each row\n")
        f.write("- `prediction_results.csv`: predicted vs actual satisfaction labels\n")
        f.write("- `prediction_confusion_matrix.csv`: grouped prediction/actual counts\n")


def main():
    spark = SparkSession.builder.appName("ECommerceBatchAnalysis").getOrCreate()
    ensure_output_dir()
    df = load_dataset(spark)
    dataset_rows = df.count()

    print("\n=== Input Preview ===")
    df.show(10, truncate=False)
    save_dataframe(df.limit(10), "input_preview.csv")

    _, _, at_risk_df = run_segmentation(df)
    silhouette, _, _ = run_clustering(df)
    accuracy, _, _ = run_prediction(df)
    write_summary(dataset_rows, at_risk_df, silhouette, accuracy)

    spark.stop()


if __name__ == "__main__":
    main()
