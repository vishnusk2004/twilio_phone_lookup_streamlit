import streamlit as st
import pandas as pd
from twilio.rest import Client
import time

st.set_page_config(page_title="Twilio Line Lookup", page_icon="📞")

st.title("📞 Phone Type Identifier")
st.write("Upload a file to distinguish between **Landlines** and **Cell phones**.")

# 1. Sidebar for Credentials
with st.sidebar:
    st.header("API Configuration")
    acc_sid = st.text_input("Twilio Account SID", type="password")
    auth_token = st.text_input("Twilio Auth Token", type="password")
    st.info("Cost: ~$0.01 per unique number.")

# 2. File Upload
uploaded_file = st.file_uploader("Choose an Excel or CSV file", type=['csv', 'xlsx'])

if uploaded_file and acc_sid and auth_token:
    # Load Data
    df = pd.read_csv(uploaded_file) if uploaded_file.name.endswith('.csv') else pd.read_excel(uploaded_file)
    
    st.write(f"Loaded **{len(df)}** rows.")
    column_to_check = st.selectbox("Select the Phone Number column", df.columns)
    
    if st.button("Start Processing"):
        client = Client(acc_sid, auth_token)
        results = []
        
        # Deduplication to save money
        unique_numbers = df[column_to_check].dropna().unique()
        st.warning(f"Found {len(unique_numbers)} unique numbers. Estimated cost: ${len(unique_numbers) * 0.01:.2f}")
        
        cache = {}
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        for i, number in enumerate(unique_numbers):
            try:
                # 1. Clean the number and forcefully add the '+' back if it's missing
                raw_num = str(number).strip().replace(".0", "")
                clean_num = "+" + raw_num.lstrip("+") 
                
                # 2. Call Twilio Lookup V2
                lookup = client.lookups.v2.phone_numbers(clean_num).fetch(fields='line_type_intelligence')
                
                # 3. Safely handle the response (fallback to an empty dict if None)
                lt_info = lookup.line_type_intelligence or {}
                
                line_type = lt_info.get('type') or 'Unknown'
                carrier = lt_info.get('carrier_name') or 'Unknown'
                cache[number] = {"Line_Type": line_type, "Carrier": carrier}
                
            except Exception as e:
                cache[number] = {"Line_Type": "Error/Invalid", "Carrier": str(e)}
            
            # Update Progress
            progress = (i + 1) / len(unique_numbers)
            progress_bar.progress(progress)
            status_text.text(f"Processing {i+1}/{len(unique_numbers)}...")

        # Map results back to original dataframe
        df['Line_Type'] = df[column_to_check].map(lambda x: cache.get(x, {}).get('Line_Type', 'N/A'))
        df['Carrier'] = df[column_to_check].map(lambda x: cache.get(x, {}).get('Carrier', 'N/A'))
        
        st.success("Processing Complete!")
        st.dataframe(df.head())
        
        # Download Button
        csv = df.to_csv(index=False).encode('utf-8')
        st.download_button("📥 Download Results", csv, "processed_numbers.csv", "text/csv")

elif not acc_sid:
    st.info("Please enter your Twilio credentials in the sidebar to begin.")