class NexusError(Exception):
    """Base error for user-facing NEXUS failures."""

class ConfigurationError(NexusError): pass
class ProviderError(NexusError): pass
class AuthenticationError(ProviderError): pass
class RateLimitError(ProviderError): pass
class ModelUnavailableError(ProviderError): pass
class ContextLimitError(ProviderError): pass
class ToolError(NexusError): pass
class ToolTimeoutError(ToolError): pass
class PermissionDeniedError(ToolError): pass
class ValidationError(NexusError): pass
class WorkspaceError(NexusError): pass
class SessionError(NexusError): pass
class PluginError(NexusError): pass
class CancellationError(NexusError): pass
