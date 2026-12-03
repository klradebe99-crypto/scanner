# -----------------------------

#for generating and scanning encrypted QR codes for Smart Grocery products

# -------------------------------
from flask import Flask, render_template, request, jsonify, send_file
from io import BytesIO
import qrcode
from cryptography.fernet import Fernet
import base64
import cv2
import numpy as np
from pyzbar.pyzbar import decode
from PIL import Image
import time
import requests
from flask_cors import CORS

app = Flask(__name__)
CORS(app)  # Enable CORS for all routes

# Constants
PASSWORD = "cosc5"
BASE_URL = "https://www.smartgrocery.co.za/store/"

# Encryption functions
def get_fernet_key(password):
    padded_password = password.ljust(32)[:32].encode()
    return base64.urlsafe_b64encode(padded_password)

def encrypt_data(data, password):
    f = Fernet(get_fernet_key(password))
    return f.encrypt(data.encode()).decode()

def decrypt_data(encrypted_data, password):
    try:
        f = Fernet(get_fernet_key(password))
        return f.decrypt(encrypted_data.encode()).decode()
    except:
        return None

# QR Generation
def generate_qr(data):
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#4CAF50", back_color="white")
    buffered = BytesIO()
    img.save(buffered, format="PNG")
    return buffered.getvalue()

def enhance_image_for_qr(image):
    """Enhance image for better QR detection"""
    if isinstance(image, Image.Image):
        img_array = np.array(image)
    else:
        img_array = image
    
    # Convert to grayscale
    gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
    
    # Apply adaptive thresholding
    enhanced = cv2.adaptiveThreshold(
        gray, 255, 
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C, 
        cv2.THRESH_BINARY, 11, 2
    )
    
    return enhanced

def scan_qr_from_image(image):
    """Scan QR code from image with multiple attempts"""
    # First try with the original image
    decoded_objects = decode(image)
    if decoded_objects:
        return decoded_objects[0]
    
    # If not found, try with enhanced image
    enhanced = enhance_image_for_qr(image)
    decoded_objects = decode(enhanced)
    if decoded_objects:
        return decoded_objects[0]
    
    # If still not found, try with blurred image
    blurred = cv2.GaussianBlur(enhanced, (3, 3), 0)
    decoded_objects = decode(blurred)
    if decoded_objects:
        return decoded_objects[0]
    
    return None

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/generate', methods=['POST'])
def generate():
    path = request.form.get('path')
    if not path:
        return jsonify({'error': 'Please enter a product path'}), 400
    
    full_url = f"{BASE_URL}{path}"
    encrypted_data = encrypt_data(full_url, PASSWORD)
    qr_img = generate_qr(encrypted_data)
    
    return send_file(
        BytesIO(qr_img),
        mimetype='image/png',
        as_attachment=True,
        download_name='smartgrocery_qr.png'
    )

@app.route('/scan/upload', methods=['POST'])
def scan_upload():
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    try:
        start_time = time.time()
        image = Image.open(file.stream)
        
        # Scan the QR code
        qr_data = scan_qr_from_image(image)
        
        if not qr_data:
            return jsonify({
                'status': 'invalid', 
                'message': 'No QR code detected',
                'processing_time': f"{time.time() - start_time:.2f}s"
            })
        
        scanned_data = qr_data.data.decode('utf-8')
        decrypted_data = decrypt_data(scanned_data, PASSWORD)
        
        if decrypted_data and decrypted_data.startswith(BASE_URL):
            return jsonify({
                'status': 'valid',
                'message': 'Valid Smart Grocery Product',
                'data': decrypted_data,
                'product_url': decrypted_data,
                'processing_time': f"{time.time() - start_time:.2f}s"
            })
        else:
            return jsonify({
                'status': 'invalid',
                'message': 'Invalid QR code or not a Smart Grocery product',
                'processing_time': f"{time.time() - start_time:.2f}s"
            })
    except Exception as e:
        return jsonify({'error': f'Error processing image: {str(e)}'}), 500

# Proxy endpoint for cart functionality
@app.route('/api/proxy', methods=['GET'])
def api_proxy():
    endpoint = request.args.get('endpoint')
    
    if not endpoint:
        return jsonify({'error': 'Endpoint parameter required'}), 400
    
    try:
        response = requests.get(f'https://www.smartgrocery.co.za/{endpoint}')
        return response.content, response.status_code
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# Mock cart endpoint for local development
@app.route('/store/<path:subpath>')
def mock_store_api(subpath):
    if 'get_refreshed_cart_fragment' in subpath:
        return """
        <div class="cart-count">0</div>
        <a href="/store/cart/">View cart</a>
        """
    return jsonify({'error': 'Mock endpoint not implemented'}), 404

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)