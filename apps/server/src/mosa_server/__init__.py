"""mosa-server: the installable lab server. A thin HTTP layer over mosa-core and mosa-envelope.

Layers (outer to inner):
  api/routes   HTTP only: parse, call a service, return a schema
  services     the only place that talks to mosa-core / mosa-envelope
  schemas      request and response models shared with the console (see /openapi.json)
  core         settings and app wiring
"""
__version__ = "0.1.0"
