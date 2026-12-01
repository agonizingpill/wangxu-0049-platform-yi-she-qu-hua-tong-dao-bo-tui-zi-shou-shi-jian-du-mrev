"""Estimate two independent fader targets using shared standardized gesture inputs."""
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from domain.gesture_history import FIELDS

ALPHA=.65


def _matrix(rows):
    return (np.array([[row[key] for key in FIELDS] for row in rows]),
            np.array([[row["gain_db"],row["delay_ms"]] for row in rows]))


def train(rows):
    """Fit the scaler and multi-output Ridge model returned for later prediction."""
    x,y=_matrix(rows)
    pre=StandardScaler().fit(x)
    model=Ridge(alpha=ALPHA).fit(pre.transform(x),y)
    return pre,model


def rmse(pre,model,rows):
    """Root mean square error for gain and delay over the supplied samples."""
    x,y=_matrix(rows)
    error=model.predict(pre.transform(x))-y
    return np.sqrt(np.mean(error**2,axis=0)).tolist()
