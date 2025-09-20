from flask import Flask, render_template, request, redirect, url_for, session, flash
import mysql.connector

app = Flask(__name__)
app.secret_key = "supersecretkey"

def get_db_connection():
    return mysql.connector.connect(
        host="localhost",      # change if your MySQL is hosted elsewhere
        user="root",           # your MySQL username
        password="",           # your MySQL password
        database="ecoms3rddb"      # your database name
    )

@app.route("/")
def index():
    category = request.args.get("category")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if category:
        cursor.execute("""
            SELECT p.*, u.username 
            FROM products p
            JOIN users u ON p.user_id = u.id
            WHERE p.category = %s
        """, (category,))
    else:
        cursor.execute("""
            SELECT p.*, u.username 
            FROM products p
            JOIN users u ON p.user_id = u.id
        """)
    
    products = cursor.fetchall()
    conn.close()
    return render_template("index.html", products=products)


@app.route("/send_message/<int:product_id>/<int:seller_id>", methods=["POST"])
def send_message(product_id, seller_id):
    if "user_id" not in session:
        flash("Please login to send messages.", "error")
        return redirect(url_for("login"))

    message = request.form["message"]
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO messages (product_id, sender_id, receiver_id, message)
        VALUES (%s, %s, %s, %s)
    """, (product_id, session["user_id"], seller_id, message))
    conn.commit()
    conn.close()

    flash("Message sent to seller!", "success")
    return redirect(url_for("product_detail", product_id=product_id))

@app.route("/product/<int:product_id>")
def product_detail(product_id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT p.*, u.username, u.id as seller_id
        FROM products p
        JOIN users u ON p.user_id = u.id
        WHERE p.id = %s
    """, (product_id,))
    product = cursor.fetchone()
    conn.close()

    if not product:
        flash("Product not found.", "error")
        return redirect(url_for("index"))

    return render_template("product_detail.html", product=product)

@app.route("/chat/<int:product_id>/<int:other_user_id>", methods=["GET", "POST"])
def chat(product_id, other_user_id):
    if "user_id" not in session:
        flash("Please login to access chat.", "error")
        return redirect(url_for("login"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Get product info
    cursor.execute("SELECT * FROM products WHERE id=%s", (product_id,))
    product = cursor.fetchone()

    # Fetch conversation between logged in user and other user
    cursor.execute("""
        SELECT m.*, u.username AS sender_name
        FROM messages m
        JOIN users u ON m.sender_id = u.id
        WHERE m.product_id=%s 
          AND ((m.sender_id=%s AND m.receiver_id=%s) OR (m.sender_id=%s AND m.receiver_id=%s))
        ORDER BY m.created_at ASC
    """, (product_id, session["user_id"], other_user_id, other_user_id, session["user_id"]))
    messages = cursor.fetchall()

    if request.method == "POST":
        msg = request.form["message"]
        cursor.execute("""
            INSERT INTO messages (product_id, sender_id, receiver_id, message)
            VALUES (%s, %s, %s, %s)
        """, (product_id, session["user_id"], other_user_id, msg))
        conn.commit()
        return redirect(url_for("chat", product_id=product_id, other_user_id=other_user_id))

    conn.close()
    return render_template("chat.html", product=product, messages=messages, other_user_id=other_user_id)




@app.route("/seller_dashboard")
def seller_dashboard():
    if "user_id" not in session or not session.get("is_seller"):
        flash("You must be a seller to access this page.", "error")
        return redirect(url_for("index"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Fetch seller products
    cursor.execute("SELECT * FROM products WHERE user_id=%s", (session["user_id"],))
    products = cursor.fetchall()

    # Fetch grouped customer chats (latest message per buyer + product)
    cursor.execute("""
        SELECT m.sender_id AS buyer_id, u.username AS buyer_name,
               m.product_id, p.name AS product_name,
               m.message AS last_message, m.created_at AS last_time
        FROM messages m
        JOIN users u ON m.sender_id = u.id
        JOIN products p ON m.product_id = p.id
        WHERE m.receiver_id = %s
        AND m.id = (
            SELECT MAX(id) FROM messages 
            WHERE sender_id = m.sender_id 
              AND product_id = m.product_id
              AND receiver_id = %s
        )
        ORDER BY m.created_at DESC
    """, (session["user_id"], session["user_id"]))
    chats = cursor.fetchall()

    conn.close()
    return render_template("seller_dashboard.html", products=products, chats=chats)


@app.route("/add_product", methods=["GET", "POST"])
def add_product():
    if "user_id" not in session or not session.get("is_seller"):
        flash("You must be a seller to add products.", "error")
        return redirect(url_for("index"))

    if request.method == "POST":
        name = request.form["name"]
        description = request.form["description"]
        price = request.form["price"]
        stock = request.form["stock"]
        image_url = request.form["image_url"]
        category = request.form["category"]

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO products (user_id, name, description, price, stock, image_url, category) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (session["user_id"], name, description, price, stock, image_url, category)
        )
        conn.commit()
        conn.close()

        flash("Product added successfully!", "success")
        return redirect(url_for("seller_dashboard"))

    return render_template("add_product.html")

@app.route("/seller/edit_product/<int:product_id>", methods=["GET", "POST"])
def edit_product(product_id):
    if "user_id" not in session or not session.get("is_seller"):
        flash("Only sellers can edit products.", "error")
        return redirect(url_for("index"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM products WHERE id=%s AND user_id=%s", (product_id, session["user_id"]))
    product = cursor.fetchone()

    if not product:
        conn.close()
        flash("Product not found or not yours.", "error")
        return redirect(url_for("seller_dashboard"))

    if request.method == "POST":
        name = request.form["name"]
        description = request.form["description"]
        price = request.form["price"]
        stock = request.form["stock"]
        image_url = request.form["image_url"]

        cursor.execute("""
            UPDATE products SET name=%s, description=%s, price=%s, stock=%s, image_url=%s
            WHERE id=%s AND user_id=%s
        """, (name, description, price, stock, image_url, product_id, session["user_id"]))
        conn.commit()
        conn.close()

        flash("Product updated successfully!", "success")
        return redirect(url_for("seller_dashboard"))

    conn.close()
    return render_template("edit_product.html", product=product)

@app.route("/seller/delete_product/<int:product_id>")
def delete_product(product_id):
    if "user_id" not in session or not session.get("is_seller"):
        flash("Only sellers can delete products.", "error")
        return redirect(url_for("index"))

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM products WHERE id=%s AND user_id=%s", (product_id, session["user_id"]))
    conn.commit()
    conn.close()

    flash("Product deleted successfully!", "success")
    return redirect(url_for("seller_dashboard"))



@app.route("/apply_seller", methods=["GET", "POST"])
def apply_seller():
    if "user_id" not in session or session.get("role") != "user":
        flash("Only normal users can apply to become sellers.", "error")
        return redirect(url_for("index"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Fetch current user info
    cursor.execute("SELECT * FROM users WHERE id=%s", (session["user_id"],))
    user = cursor.fetchone()

    # ✅ Check if profile info is complete
    if not user["email"] or not user["address"] or not user["phone"]:
        conn.close()
        flash("Please complete your profile (email, address, phone) before applying as a seller.", "error")
        return redirect(url_for("profile"))

    if request.method == "POST":
        email = request.form["email"]
        address = request.form["address"]
        phone = request.form["phone"]
        store_name = request.form["store_name"]
        product_genre = request.form["product_genre"]

        # Insert new seller application
        cursor.execute("""
            INSERT INTO seller_applications 
            (user_id, email, address, phone, store_name, product_genre, status)
            VALUES (%s, %s, %s, %s, %s, %s, 'pending')
        """, (session["user_id"], email, address, phone, store_name, product_genre))
        conn.commit()
        conn.close()

        flash("Your application has been submitted. Please wait for admin approval.", "success")
        return redirect(url_for("profile"))

    conn.close()
    return render_template("apply_seller.html", user=user)

@app.route("/admin/dashboard")
def admin_dashboard():
    if "user_id" not in session or session.get("role") != "admin":
        flash("Access denied. Admins only.", "error")
        return redirect(url_for("index"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT sa.*, u.username FROM seller_applications sa JOIN users u ON sa.user_id = u.id ORDER BY sa.created_at DESC")
    applications = cursor.fetchall()
    conn.close()

    return render_template("admin_dashboard.html", applications=applications)

@app.route("/admin/approve/<int:app_id>")
def approve_seller(app_id):
    if "user_id" not in session or session.get("role") != "admin":
        flash("Access denied. Admins only.", "error")
        return redirect(url_for("index"))

    conn = get_db_connection()
    cursor = conn.cursor()

    # Get user_id of the application
    cursor.execute("SELECT user_id FROM seller_applications WHERE id=%s", (app_id,))
    app = cursor.fetchone()

    if app:
        user_id = app[0]
        cursor.execute("UPDATE users SET is_seller=1 WHERE id=%s", (user_id,))
        cursor.execute("UPDATE seller_applications SET status='approved' WHERE id=%s", (app_id,))
        conn.commit()
        flash("Seller approved successfully!", "success")
    else:
        flash("Application not found.", "error")

    conn.close()
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/reject/<int:app_id>")
def reject_seller(app_id):
    if "user_id" not in session or session.get("role") != "admin":
        flash("Access denied. Admins only.", "error")
        return redirect(url_for("index"))

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE seller_applications SET status='rejected' WHERE id=%s", (app_id,))
    conn.commit()
    conn.close()
    flash("Seller application rejected.", "info")
    return redirect(url_for("admin_dashboard"))

@app.route("/profile", methods=["GET", "POST"])
def profile():
    if "user_id" not in session:
        flash("Please log in to access profile.", "error")
        return redirect(url_for("login"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Fetch user data
    cursor.execute("SELECT * FROM users WHERE id = %s", (session["user_id"],))
    user = cursor.fetchone()

    # Check for pending application
    cursor.execute("SELECT id FROM seller_applications WHERE user_id=%s AND status='pending'", (session["user_id"],))
    pending = cursor.fetchone()
    if pending:
        user["has_pending_app"] = True

    if request.method == "POST":
        if "update_info" in request.form:
            email = request.form["email"]
            address = request.form["address"]
            phone = request.form["phone"]
            cursor.execute(
                "UPDATE users SET email=%s, address=%s, phone=%s WHERE id=%s",
                (email, address, phone, session["user_id"])
            )
            conn.commit()
            flash("Profile updated!", "success")

        elif "change_password" in request.form:
            new_password = request.form["new_password"]
            cursor.execute(
                "UPDATE users SET password=%s WHERE id=%s",
                (new_password, session["user_id"])
            )
            conn.commit()
            flash("Password changed successfully!", "success")

        return redirect(url_for("profile"))

    conn.close()
    return render_template("profile.html", user=user)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]  # plain text password

        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("INSERT INTO users (username, password) VALUES (%s, %s)", (username, password))
            conn.commit()
            flash("Registration successful! Please login.", "success")
            return redirect(url_for("login"))
        except:
            flash("Username already exists!", "error")
        finally:
            conn.close()
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE username=%s AND password=%s", (username, password))
        user = cursor.fetchone()
        conn.close()

        if user:
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["is_seller"] = user["is_seller"]  # ✅ add this line
            session["role"] = user["role"]  # store role in session


            flash("Login successful!", "success")

            if user["role"] == "admin":
                return redirect(url_for("admin_dashboard"))
            else:
                return redirect(url_for("index"))
        else:
            flash("Invalid username or password.", "error")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("index"))

if __name__ == "__main__":
    app.run(debug=True)
