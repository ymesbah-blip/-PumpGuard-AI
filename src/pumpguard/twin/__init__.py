"""ESP digital twin (v0.6 research preview). Everything here is **synthetic**.

Pieces, in the order data flows through them:

* :mod:`~pumpguard.twin.plant`: hidden degradation truth + daily noisy sensors;
* :mod:`~pumpguard.twin.estimator`: Kalman filters for stage wear and bearing damage,
  and analytic-redundancy checks that catch drifting pressure gauges or flowmeters;
* :mod:`~pumpguard.twin.advisor`: when does a workover pay for itself?
* :mod:`~pumpguard.twin.decisions`: every recommendation waits for an operator;
* :mod:`~pumpguard.twin.simulation` / :mod:`~pumpguard.twin.evaluation`: run one well
  day by day, or compare maintenance policies over a simulated fleet.
"""
