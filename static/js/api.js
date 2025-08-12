/**
 * Unified API client for DOKTECH
 * Handles CSRF tokens, JSON parsing, error handling, and loading states
 */

class APIClient {
    constructor() {
        this.baseURL = '';
        this.defaultHeaders = {
            'Accept': 'application/json',
            'Content-Type': 'application/json'
        };
    }

    /**
     * Get CSRF token from meta tag
     */
    getCSRFToken() {
        const token = document.querySelector('meta[name="csrf-token"]')?.getAttribute('content');
        return token || '';
    }

    /**
     * Show error banner to user
     */
    showError(title, message, details = null) {
        // Remove existing error banners
        const existingBanners = document.querySelectorAll('.api-error-banner');
        existingBanners.forEach(banner => banner.remove());

        const banner = document.createElement('div');
        banner.className = 'alert alert-danger alert-dismissible fade show api-error-banner';
        banner.style.position = 'fixed';
        banner.style.top = '20px';
        banner.style.right = '20px';
        banner.style.zIndex = '9999';
        banner.style.maxWidth = '400px';
        
        banner.innerHTML = `
            <strong>${title}</strong><br>
            ${message}
            ${details ? `<br><small class="text-muted">${details}</small>` : ''}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        `;
        
        document.body.appendChild(banner);
        
        // Auto-hide after 10 seconds
        setTimeout(() => {
            if (banner.parentNode) {
                banner.remove();
            }
        }, 10000);
    }

    /**
     * Show success banner to user
     */
    showSuccess(message) {
        const banner = document.createElement('div');
        banner.className = 'alert alert-success alert-dismissible fade show';
        banner.style.position = 'fixed';
        banner.style.top = '20px';
        banner.style.right = '20px';
        banner.style.zIndex = '9999';
        banner.style.maxWidth = '400px';
        
        banner.innerHTML = `
            ${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        `;
        
        document.body.appendChild(banner);
        
        // Auto-hide after 5 seconds
        setTimeout(() => {
            if (banner.parentNode) {
                banner.remove();
            }
        }, 5000);
    }

    /**
     * Main fetch wrapper with unified error handling
     */
    async fetchJSON(url, options = {}) {
        const headers = { ...this.defaultHeaders };
        
        // Add CSRF token for non-GET requests
        if (options.method && options.method !== 'GET') {
            headers['X-CSRFToken'] = this.getCSRFToken();
        }

        // Merge headers
        if (options.headers) {
            Object.assign(headers, options.headers);
        }

        const fetchOptions = {
            ...options,
            headers,
            credentials: 'same-origin'
        };

        try {
            const response = await fetch(url, fetchOptions);
            
            // Check if response is JSON
            const contentType = response.headers.get('content-type');
            if (!contentType || !contentType.includes('application/json')) {
                throw new Error(`Server returned ${contentType} instead of JSON`);
            }

            let data;
            try {
                const text = await response.text();
                data = JSON.parse(text);
            } catch (parseError) {
                throw new Error('Server returned invalid JSON');
            }

            // Handle API error responses
            if (!response.ok) {
                const errorCode = data.error?.code || `HTTP_${response.status}`;
                const errorMessage = data.error?.message || `Server error: ${response.status}`;
                const errorDetails = data.error?.details;
                
                throw new APIError(errorCode, errorMessage, response.status, errorDetails);
            }

            // Check for application-level errors
            if (data.ok === false) {
                const errorCode = data.error?.code || 'UNKNOWN_ERROR';
                const errorMessage = data.error?.message || 'An unknown error occurred';
                const errorDetails = data.error?.details;
                
                throw new APIError(errorCode, errorMessage, response.status, errorDetails);
            }

            return data;

        } catch (error) {
            if (error instanceof APIError) {
                throw error;
            }

            // Handle network and other errors
            if (error.name === 'TypeError' && error.message.includes('fetch')) {
                throw new APIError('NETWORK_ERROR', 'Unable to connect to server. Please check your connection.', 0);
            }

            if (error.name === 'AbortError') {
                throw new APIError('TIMEOUT_ERROR', 'Request timed out. Please try again.', 0);
            }

            throw new APIError('UNKNOWN_ERROR', error.message || 'An unexpected error occurred', 0);
        }
    }

    /**
     * GET request
     */
    async get(url) {
        return this.fetchJSON(url, { method: 'GET' });
    }

    /**
     * POST request
     */
    async post(url, data = null, options = {}) {
        const fetchOptions = {
            method: 'POST',
            credentials: 'same-origin',
            ...options
        };

        if (data) {
            fetchOptions.body = JSON.stringify(data);
        }

        return this.fetchJSON(url, fetchOptions);
    }

    /**
     * PUT request
     */
    async put(url, data = null) {
        return this.fetchJSON(url, {
            method: 'PUT',
            body: data ? JSON.stringify(data) : null
        });
    }

    /**
     * DELETE request
     */
    async delete(url) {
        return this.fetchJSON(url, { method: 'DELETE' });
    }
}

/**
 * Custom error class for API errors
 */
class APIError extends Error {
    constructor(code, message, status, details = null) {
        super(message);
        this.name = 'APIError';
        this.code = code;
        this.status = status;
        this.details = details;
    }
}

// Create global instance
window.api = new APIClient();
window.APIError = APIError;

// Utility functions for common UI patterns
window.withLoadingButton = async function(buttonElement, asyncFunction) {
    const originalText = buttonElement.innerHTML;
    const originalDisabled = buttonElement.disabled;
    
    try {
        buttonElement.disabled = true;
        buttonElement.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Loading...';
        
        const result = await asyncFunction();
        return result;
    } finally {
        buttonElement.disabled = originalDisabled;
        buttonElement.innerHTML = originalText;
    }
};