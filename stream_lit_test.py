import streamlit as st
import pandas as pd
from twilio.rest import Client
import re

st.set_page_config(page_title="Phone Type Sorter", page_icon="📞", layout="wide")

st.title("📞 Phone Type Sorter")
st.write("Upload a file. The tool will scan your contact columns and rearrange them into Mobile, Landline, and VoIP buckets.")

# 1. Sidebar for Credentials
with st.sidebar:
    st.header("API Configuration")
    acc_sid = st.text_input("Twilio Account SID", type="password")
    auth_token = st.text_input("Twilio Auth Token", type="password")
    st.info("Uses Line_Type_Intelligence lookup to minimize costs.")

# 2. File Upload
uploaded_file = st.file_uploader("Choose an Excel or CSV file", type=['csv', 'xlsx'])

if uploaded_file and acc_sid and auth_token:
    # Load Data
    df = pd.read_csv(uploaded_file) if uploaded_file.name.endswith('.csv') else pd.read_excel(uploaded_file)
    
    st.write(f"Loaded **{len(df)}** rows.")
    
    # Allow selecting MULTIPLE columns that contain phone numbers
    st.write("Select the columns that contain phone numbers (The tool reads these left to right):")
    phone_columns = st.multiselect("Select Phone Columns", df.columns)
    
    if phone_columns and st.button("Start Processing"):
        client = Client(acc_sid, auth_token)
        
        # Deduplication: Flatten all selected columns to find unique numbers
        all_numbers = pd.concat([df[col] for col in phone_columns]).dropna().unique()
        st.warning(f"Found {len(all_numbers)} unique numbers. Estimated cost: ${len(all_numbers) * 0.008:.2f}")
        
        cache = {}
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        # Step 1: Bulk check all unique numbers with Twilio
        for i, number in enumerate(all_numbers):
            try:
                # Clean out parentheses, dashes, and spaces. Keep only digits.
                raw_num = str(number)
                digits_only = re.sub(r'\D', '', raw_num)
                
                # Skip if the cell was completely empty or had no numbers
                if not digits_only:
                    cache[number] = 'invalid'
                    continue

                # If it's a 10-digit US number, add the +1 country code.
                if len(digits_only) == 10:
                    clean_num = "+1" + digits_only
                else:
                    clean_num = "+" + digits_only.lstrip("+")
                
                lookup = client.lookups.v2.phone_numbers(clean_num).fetch(fields='line_type_intelligence')
                lt_info = lookup.line_type_intelligence or {}
                
                # Store the raw type in cache
                cache[number] = lt_info.get('type', 'unknown').lower()
                
            except Exception as e:
                cache[number] = "error"
            
            progress_bar.progress((i + 1) / len(all_numbers))
            status_text.text(f"Fetching data from Twilio: {i+1}/{len(all_numbers)}...")

        status_text.text("Sorting numbers into columns...")

        # Step 2: Function to sort a single row into the new buckets
        def sort_row_numbers(row):
            mobiles, landlines, voips = [], [], []
            
            # Read left to right from the selected columns
            for col in phone_columns:
                num = row[col]
                # Skip empty cells
                if pd.isna(num) or str(num).strip() == "" or str(num).strip() == "nan":
                    continue
                    
                l_type = cache.get(num, 'unknown')
                
                # Categorize based on Twilio's response
                if l_type == 'mobile':
                    mobiles.append(num)
                elif 'voip' in l_type:  # Catches 'fixedVoip' and 'nonFixedVoip'
                    voips.append(num)
                elif l_type == 'landline' or l_type == 'fixed':
                    landlines.append(num)
            
            # Return the new structured columns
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
            })

        # Apply the sorting function to every row
        new_columns_df = df.apply(sort_row_numbers, axis=1)
        
        # Drop the old unstructured phone columns and attach the newly sorted ones
        final_df = pd.concat([df.drop(columns=phone_columns), new_columns_df], axis=1)
        
        st.success("Processing Complete!")
        st.dataframe(final_df.head())
        
        # Download Button
        csv = final_df.to_csv(index=False).encode('utf-8')
        st.download_button("📥 Download Sorted Contacts", csv, "sorted_contacts.csv", "text/csv")

elif not acc_sid:
    st.info("Please enter your Twilio credentials in the sidebar to begin.")