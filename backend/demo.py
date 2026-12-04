"""Opt-in eight-agent synthetic replay: python -m uvicorn backend.demo:app"""
from backend.main import create_app
from backend.runtime.replay import network, Scenario

app = create_app(Scenario,default_network=lambda:network(8),availability=lambda engine:engine.observed_lanes)
