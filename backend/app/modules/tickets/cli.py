"""`make ticket-key`: print a new QR ticket signing key (D-049) for .env."""

from app.modules.tickets.signing import new_key_lines

if __name__ == "__main__":
    print("# Add these two lines to .env (never commit them, never share them):")
    for line in new_key_lines():
        print(line)
