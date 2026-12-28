# FestTicketManagement

An event-ticketing and QR check-in platform created with **Flask**, **MySQL** and **Razorpay** for a college event based on the given conditions.

## Deployed Application link
https://festticketsmanagement-production-0ab6b728.up.railway.app

## Features

### 1. Login/Register Page
This page asks for email ID, password and registration number (in case of attendee) and redirects to the next page depending on role of the person logging in/registering.
The Email ID box accepts only emails ending with `@vitstudent.ac.in` for students and `@vit.ac.in` for faculty and admins.

### 2. Attendee Dashboard
The attendees can access the following:
* Booking a ticket
* Payment portal - Razorpay integration
  * This portal will close in 5 minutes automatically
* Respective token QR codes to be shown before entering.
* Details about the event such as date, time, venue.

### 3. Organiser Dashboard
The organisers can access the following:
* Total number of tickets sold
* Active seat-locks
* Scanned QR codes
* QR code scanner
* Organiser/Crew pass
* Total fund received
Demo Organiser Portal credentials:
- **Email ID:** admin@vit.ac.in
- **Password:** admin@123
- No registration number required for admins

### 4. Razorpay Integration
Order creation and signature verification after payment completion.
Razorpay, in this application, is used in Test Mode.

### 5. Security
Environment variables (passwords and secret codes) protected via `.env` and hidden from git by  `.gitignore` files.

## Tech
- **Backend:** Python, Flask
- **Database:** MySQL
- **Payment:** Razorpay
- **Frontend:** HTML, CSS, JavaScript, Figma

## Set-up
1. **Install Dependencies**
    ```bash
   pip install flask mysql-connector-python razorpay qrcode pillow dotenv
   ```
2. **Environment Variables**
   ```bash
   RAZORPAY_KEY_ID = 
   RAZORPAY_KEY_SECRET = 
   FLASK_SECRET_KEY = 
   DB_HOST = localhost
   DB_USER = root
   DB_PWD = 
   DB = csi_i2q1
   ```
3. **Run the application**
   ```bash
   python app.py
   ```

## Technical Decisions
1. **Flask(Python):** Chosen for its light-weight structure and quick set-up of REST APIs.
2. **MySQL:** Used as relational database to store all entered data in a structured manner and avoid double bookings.
3. **`html5-qrcode`:** Allows browser-based QR scanning without requiring an external app.
4. **Environment Variables:** Keeps database passwords, API keys etc., safe.

## Identified Edge Cases
1. **Double Booking:** Resolved by locking a seat on the server and throwing a 409 error when passes are sold out.
2. **Multiple Entry for same QR code:** Once a QR code is scanned it is marked as checked-in, and hence cannot be used more than once.
3. **Payment Issues:** Bookings are only confirmed after verifying order ID, payment ID and signature.
4. **Abandoned or Incomplete Check-outs:** If the 5-minute timer runs out, or user clicks on the cancel button, the ticket is automatically released, and the ticket counter is incremented by 1.
