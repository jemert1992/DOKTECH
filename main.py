# Import optimized app for faster startup
try:
    from app_optimized import app
    print("Using optimized app for better performance")
except ImportError:
    # Fallback to original app
    from app import app
    print("Using original app")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
