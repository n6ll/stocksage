import tkinter as tk
from tkinter import messagebox, ttk
import requests
import mysql.connector
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
import numpy as np
import re
from datetime import datetime
import matplotlib.pyplot as plt

def getSymbols():
    return [
        "AAPL", "MSFT", "GOOGL", "AMZN", "TSLA", "FB", "NFLX",
        "NVDA", "INTC", "BABA", "RELIANCE", "TCS", "HDFC", "ICICI", "INFY"
    ]

symbols = getSymbols()

def connectToDB():
    try:
        conn = mysql.connector.connect(
            host="localhost",
            user="root",
            password="capj",
            database="stock"
        )
        return conn
    except mysql.connector.Error as e:
        messagebox.showerror("DB Error", f"Failed to connect: {e}")
        return None

def fetchData(symbol):
    API_KEY = "AFAIJMBQ3GC9VZHZ"
    url = f"https://www.alphavantage.co/query?function=TIME_SERIES_DAILY&symbol={symbol}&apikey={API_KEY}"
    try:
        r = requests.get(url)
        r.raise_for_status()
        data = r.json()
        if "Time Series (Daily)" in data:
            if not data["Time Series (Daily)"]:
                messagebox.showwarning("No Data", f"No data available for the symbol: {symbol}.")
                return None
            return data["Time Series (Daily)"]
        else:
            messagebox.showerror("API Error", f"Failed to fetch data for {symbol}. {data.get('Error Message', 'No data available.')}") 
            return None
    except requests.RequestException as e:
        messagebox.showerror("API Error", f"Failed to fetch: {e}")
        return None

def saveData(symbol, ts):
    conn = connectToDB()
    if conn:
        cur = conn.cursor()
        cur.execute("SELECT MAX(date) FROM stocks WHERE stock_symbol = %s", (symbol,))
        existing_date = cur.fetchone()[0]
        if existing_date:
            latest_date = max(pd.to_datetime(date) for date in ts.keys()).date()
            if existing_date >= latest_date:
                messagebox.showwarning("Warning", f"Data for {symbol} is already up-to-date (last date: {existing_date}).")
                conn.close()
                return
            cur.execute("DELETE FROM stocks WHERE stock_symbol = %s", (symbol,))

        cur.execute("""    
            CREATE TABLE IF NOT EXISTS stocks (
                id INT AUTO_INCREMENT PRIMARY KEY,
                stock_symbol VARCHAR(10),
                date DATE,
                open DECIMAL(10, 2),
                close DECIMAL(10, 2),
                high DECIMAL(10, 2),
                low DECIMAL(10, 2),
                volume INT,
                UNIQUE KEY(stock_symbol, date)
            )
        """)
        for date, vals in ts.items():
            cur.execute("""  
                INSERT INTO stocks (stock_symbol, date, open, close, high, low, volume)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                open = VALUES(open),
                close = VALUES(close),
                high = VALUES(high),
                low = VALUES(low),
                volume = VALUES(volume)
            """, (
                symbol, date, vals["1. open"], vals["4. close"],
                vals["2. high"], vals["3. low"], vals["5. volume"]
            ))
        conn.commit()
        cur.close()
        conn.close()
        messagebox.showinfo("Success", "Data stored!")
    else:
        messagebox.showerror("DB Error", "Cannot connect.")

def makePrediction(symbol, pred_date=None):
    conn = connectToDB()
    if conn:
        query = "SELECT date, close FROM stocks WHERE stock_symbol = %s ORDER BY date"
        df = pd.read_sql(query, conn, params=(symbol,))
        conn.close()
        if df.empty:
            return None
        df['date'] = pd.to_datetime(df['date'])
        df['days'] = (df['date'] - df['date'].min()).dt.days

        model = RandomForestRegressor(n_estimators=100).fit(df[['days']], df['close'])
        
        if pred_date is None:
            today = datetime.now().date()
            last_traded_day = df['date'].max().date()
            market_close_time = datetime.now().replace(hour=16, minute=0, second=0, microsecond=0)
            if today == last_traded_day and datetime.now() < market_close_time:
                messagebox.showwarning("Warning", "Market is still open; cannot predict today's price yet.")
                return None
            elif today > last_traded_day:
                pred_date = today

        if isinstance(pred_date, str):
            pred_date = datetime.strptime(pred_date, "%Y-%m-%d").date()
        if pred_date < datetime.now().date():
            messagebox.showerror("Error", "Prediction date cannot be in the past.")
            return None

        days = (pd.to_datetime(pred_date) - df['date'].min()).days
        pred_price = model.predict(np.array([[days]]))[0]
        return pred_price
    else:
        return None

def plotClosingPrices(df, symbol):
    plt.figure(figsize=(10, 5))
    plt.plot(df['date'], df['close'], label='Historical Close Prices', color='blue')
    plt.title(f'{symbol} Closing Prices')
    plt.xlabel('Date')
    plt.ylabel('Close Price ($)')
    plt.xticks(rotation=45)
    plt.legend()
    plt.tight_layout()
    plt.show()

def onFetchStore():
    symbol = symbol_entry.get().upper()
    if validateSymbol(symbol):
        ts = fetchData(symbol)
        if ts:
            saveData(symbol, ts)

def onPredict():
    symbol = symbol_entry.get().upper()
    pred_date = date_entry.get()
    if validateSymbol(symbol):
        if not pred_date:
            pred_price = makePrediction(symbol)
        elif validateDate(pred_date):
            pred_price = makePrediction(symbol, pred_date)
        else:
            messagebox.showerror("Error", "Invalid date format (YYYY-MM-DD)")
            return
        if pred_price:
            messagebox.showinfo("Prediction", f"Predicted Price for {symbol} on {pred_date or 'Next Day'}: ${pred_price:.2f}")
        else:
            messagebox.showwarning("Warning", "No data available for prediction.")

def onPlot():
    symbol = symbol_entry.get().upper()
    if validateSymbol(symbol):
        conn = connectToDB()
        if conn:
            query = "SELECT date, close FROM stocks WHERE stock_symbol = %s ORDER BY date"
            df = pd.read_sql(query, conn, params=(symbol,))
            conn.close()
            if not df.empty:
                plotClosingPrices(df, symbol)
            else:
                messagebox.showwarning("Warning", "No data available to plot.")
        else:
            messagebox.showerror("DB Error", "Cannot connect.")

def validateSymbol(symbol):
    return re.match("^[A-Z0-9]{1,5}$", symbol) and symbol in symbols

def validateDate(date_str):
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
        return True
    except ValueError:
        return False

root = tk.Tk()
root.title("StockSage: Closing Predictor")
root.geometry("400x400")

main_frame = ttk.Frame(root, padding="10 10 10 10")
main_frame.pack(expand=True, fill="both")

title_label = ttk.Label(main_frame, text="StockSage", font=("Helvetica", 16, "bold"))
title_label.pack(pady=10)

symbol_frame = ttk.Frame(main_frame, padding="5 5 5 5")
symbol_frame.pack(fill="x", pady=5)
ttk.Label(symbol_frame, text="Stock Symbol:").pack(side="left", padx=5)
symbol_entry = ttk.Combobox(symbol_frame, values=symbols)
symbol_entry.pack(side="left", fill="x", expand=True, padx=5)
symbol_entry.set("AAPL")

buttons_frame = ttk.Frame(main_frame, padding="5 5 5 5")
buttons_frame.pack(fill="x", pady=10)

ttk.Button(buttons_frame, text="Fetch & Store", command=onFetchStore).pack(side="left", expand=True, padx=5)
ttk.Button(buttons_frame, text="Predict Price", command=onPredict).pack(side="left", expand=True, padx=5)
ttk.Button(buttons_frame, text="Show/Hide Graph", command=onPlot).pack(side="left", expand=True, padx=5)

date_frame = ttk.Frame(main_frame, padding="5 5 5 5")
date_frame.pack(fill="x", pady=5)
ttk.Label(date_frame, text="Prediction Date (YYYY-MM-DD):").pack(side="left", padx=5)
date_entry = ttk.Entry(date_frame)
date_entry.pack(side="left", fill="x", expand=True, padx=5)

root.mainloop()
