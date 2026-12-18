"""EyeScan model evaluation library (metrics, calibration, confusion matrix, reports).

NumPy / scikit-learn / matplotlib only — no PyTorch imports here so the metrics
can be unit-tested and reused independently of the training stack.
"""

CLASS_NAMES = ["No DR", "Mild NPDR", "Moderate NPDR", "Severe NPDR", "PDR"]
NUM_CLASSES = 5
