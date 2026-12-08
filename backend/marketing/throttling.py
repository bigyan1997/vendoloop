from accounts.throttling import LoginEmailThrottle, LoginIPThrottle


class WaitlistIPThrottle(LoginIPThrottle):
    scope = "waitlist_ip"


class WaitlistEmailThrottle(LoginEmailThrottle):
    scope = "waitlist_email"
