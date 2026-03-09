import streamlit as st
import pandas as pd
from twilio.rest import Client
import re

st.set_page_config(page_title="Phone Type Sorter", page_icon="📞", layout="wide")

st.title("📞 Phone Type Sorter")
st.write("Upload a file. The tool will scan your contact columns and rearrange them into Mobile, Landline, VoIP, and Unknown buckets.")

# 1. Sidebar for Credentials
with st.sidebar:
    st.header("API Configuration")
    acc_sid = st.text_input("Twilio Account SID", type="password")
    auth_token = st.text_input("Twilio Auth Token", type="password")
    st.info("Uses Line_Type_Intelligence lookup ($0.008 per lookup).")

# 2. File Upload
uploaded_file = st.file_uploader("Choose an Excel or CSV file", type=['csv', 'xlsx'])

if uploaded_file and acc_sid and auth_token:
    # Load Data
    df = pd.read_csv(uploaded_file) if uploaded_file.name.endswith('.csv') else pd.read_excel(uploaded_file)
    
    st.write(f"Loaded **{len(df)}** rows.")
    
    # Auto-detect phone columns based on keywords
    phone_keywords = ['phone', 'mobile', 'landline', 'voip', 'cell']
    suggested_cols = [col for col in df.columns if any(kw in col.lower() for kw in phone_keywords)]
    
    st.write("Select the columns that contain phone numbers:")
    st.info("💡 I have auto-selected columns with 'phone' or 'landline' in the name for you.")
    
    phone_columns = st.multiselect("Select Phone Columns", df.columns, default=suggested_cols)
    
    if phone_columns:
        # --- NEW: CALCULATE COST BEFORE PROCESSING ---
        # Flatten selected columns to find unique numbers
        all_raw_data = pd.concat([df[col] for col in phone_columns]).dropna().unique()
        
        # PRE-FILTER: Remove things that are obviously not phone numbers
        valid_numbers = []
        for item in all_raw_data:
            digits = re.sub(r'\D', '', str(item))
            if len(digits) >= 10:  
                valid_numbers.append(item)
        
        # Display the live cost estimation instantly
        st.success(f"✅ Found **{len(valid_numbers)}** valid unique phone numbers. Estimated cost: **${len(valid_numbers) * 0.008:.2f}**")
        
        # Only show the process button if there are valid numbers
        if len(valid_numbers) > 0:
            if st.button("🚀 Start Processing", type="primary"):
                st.warning("⚠️ If you need to stop processing to save credits, click the **'Stop'** button in the top right corner of the screen.")
                
                # Client-proof the credentials by stripping out emojis, spaces, or hidden characters
                clean_sid = re.sub(r'[^a-zA-Z0-9]', '', acc_sid)
                clean_token = re.sub(r'[^a-zA-Z0-9]', '', auth_token)
                
                client = Client(clean_sid, clean_token)
                
                cache = {}
                debug_logs = []
                progress_bar = st.progress(0)
                status_text = st.empty()
                
                # Step 1: Bulk check all unique valid numbers with Twilio
                for i, number in enumerate(valid_numbers):
                    safe_key = str(number).strip()
                    try:
                        raw_num = str(number)
                        digits_only = re.sub(r'\D', '', raw_num)
                        
                        if len(digits_only) == 10:
                            clean_num = "+1" + digits_only
                        else:
                            clean_num = "+" + digits_only.lstrip("+")
                        
                        lookup = client.lookups.v2.phone_numbers(clean_num).fetch(fields='line_type_intelligence')
                        lt_info = lookup.line_type_intelligence or {}
                        
                        detected_type = lt_info.get('type', 'unknown').lower()
                        cache[safe_key] = detected_type
                        
                        debug_logs.append({"Original": safe_key, "Cleaned API Number": clean_num, "Twilio Type": detected_type, "Error": "None"})
                        
                    except Exception as e:
                        cache[safe_key] = "error"
                        debug_logs.append({"Original": safe_key, "Cleaned API Number": "N/A", "Twilio Type": "API Error", "Error": str(e)})
                    
                    progress_bar.progress((i + 1) / len(valid_numbers))
                    status_text.text(f"Fetching data from Twilio: {i+1}/{len(valid_numbers)}...")

                status_text.text("Sorting numbers into columns...")

                # Step 2: Function to sort a single row into the new buckets
                def sort_row_numbers(row):
                    mobiles, landlines, voips, unknowns = [], [], [], []
                    
                    for col in phone_columns:
                        num = row[col]
                        if pd.isna(num) or str(num).strip() == "" or str(num).strip() == "nan":
                            continue
                            
                        safe_key = str(num).strip()
                        l_type = cache.get(safe_key, 'unknown')
                        
                        if l_type == 'mobile':
                            mobiles.append(num)
                        elif 'voip' in l_type:
                            voips.append(num)
                        elif l_type == 'landline' or l_type == 'fixed':
                            landlines.append(num)
                        else:
                            unknowns.append(num)
                    
                    return pd.Series({
                        'Mobile1': mobiles[0] if len(mobiles) > 0 else '',
                        'Mobile2': mobiles[1] if len(mobiles) > 1 else '',
                        'Mobile3': mobiles[2] if len(mobiles) > 2 else '',
                        'Landline1': landlines[0] if len(landlines) > 0 else '',
                        'Landline2': landlines[1] if len(landlines) > 1 else '',
                        'Landline3': landlines[2] if len(landlines) > 2 else '',
                        'Voip1': voips[0] if len(voips) > 0 else '',
                        'Voip2': voips[1] if len(voips) > 1 else '',
                        'Voip3': voips[2] if len(voips) > 2 else '',
                        'Unknown1': unknowns[0] if len(unknowns) > 0 else '',
                        'Unknown2': unknowns[1] if len(unknowns) > 1 else '',
                        'Unknown3': unknowns[2] if len(unknowns) > 2 else '',
                    })

                new_columns_df = df.apply(sort_row_numbers, axis=1)
                final_df = pd.concat([df.drop(columns=phone_columns), new_columns_df], axis=1)
                
                # --- NEW: DYNAMICALLY DROP EMPTY UNKNOWN COLUMNS ---
                unknown_cols = ['Unknown1', 'Unknown2', 'Unknown3']
                for col in unknown_cols:
                    # If every single cell in this column is an empty string, drop the column
                    if (final_df[col] == "").all():
                        final_df = final_df.drop(columns=[col])
                
                st.success("Processing Complete!")
                st.dataframe(final_df.head())
                
                with st.expander("🛠️ Debug Log (Click to see Twilio's exact response)"):
                    st.dataframe(pd.DataFrame(debug_logs))
                
                csv = final_df.to_csv(index=False).encode('utf-8')
                st.download_button("📥 Download Sorted Contacts", csv, "sorted_contacts.csv", "text/csv")

elif not acc_sid:
    st.info("Please enter your Twilio credentials in the sidebar to begin.")