from app.database import engine


def test_a_dead_pooled_connection_is_replaced_before_use():
    """Without the ping, the first request after a database restart answers 500."""
    assert engine.pool._pre_ping is True
