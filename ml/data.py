"""Seeded synthetic training data for PERSON NAME token classification (Indian organisations).

generate(n_docs, seed, split) -> [{"text": str, "spans": [(start, end), ...]}]

Template syntax: {P:k} full name of person k, {F:k} first name, {L:k} surname, {I:k} initials,
{P} anonymous person, {a|b} alternation, {word} a FILL entry. A line starting "* " repeats
2-6 times with fresh people. "---" separates templates.
"""

import hashlib
import random
import re

# community: (given names, family names). All invented combinations.
GROUPS = {
    "north": (
        "Aarav Aditi Akash Alka Amit Anil Anjali Ankit Anshika Archana Arun Ashok Ayush Bhavna "
        "Chetan Deepak Deepika Dinesh Divya Gaurav Geeta Girish Harish Hemant Isha Jyoti Kajal "
        "Kamlesh Kapil Kavita Kiran Lalit Madhuri Mahesh Manish Meenakshi Mohit Mukesh Naveen "
        "Neelam Neha Nidhi Nikhil Nitin Pallavi Pankaj Pooja Pradeep Prakash Preeti Priyanka "
        "Rachna Rahul Rajesh Rakesh Ramesh Rashmi Ritu Rohit Sachin Sandeep Sangeeta Sanjay "
        "Sarita Saurabh Seema Shalini Shikha Shivam Shweta Sonam Sudhir Sunil Sunita Suresh "
        "Swati Tanvi Tarun Umesh Vandana Varun Vikas Vikram Vinod Vishal Yogesh Kundan Ramavtar "
        "Santosh Sushila Mamta Babita Rekha Usha Manoj Satish Devendra Bhupendra Shailendra",
        "Sharma Verma Gupta Agarwal Mishra Tiwari Pandey Dubey Shukla Trivedi Chaturvedi Dwivedi "
        "Srivastava Saxena Mathur Bhatnagar Nigam Asthana Yadav Chauhan Rajput Rathore Shekhawat "
        "Tomar Bhadoria Solanki Jangid Meena Gurjar Jat Poonia Godara Choudhary Bansal Goyal "
        "Mittal Jindal Singhal Garg Kansal Khandelwal Maheshwari Ojha Upadhyay Pathak Awasthi "
        "Bajpai Dixit Tripathi Rastogi Varshney Kushwaha Maurya Paswan Ahirwar Jatav Valmiki "
        "Rawat Negi Bisht Joshi Pant Uniyal Nautiyal Thakur Katoch Jha Thapliyal Sinha Prasad"),
    "punjabi": (
        "Harpreet Manpreet Gurpreet Jaspreet Amandeep Navdeep Kuldeep Sukhwinder Balwinder "
        "Parminder Rajinder Harjit Gurmeet Jasbir Simran Navneet Ramandeep Lovepreet Arshdeep "
        "Tejinder Inderjit Charanjit Paramjit Daljit Sukhdev Gurdev Baljinder Kirandeep Prabhjot "
        "Harleen Jasleen Gagandeep Satwinder Hardeep Mandeep Sandeepa Ishmeet Avneet Tavleen",
        "Sandhu Sidhu Gill Grewal Dhillon Brar Bajwa Randhawa Chahal Cheema Virk Sohi Mann Aulakh "
        "Bhullar Sekhon Dhaliwal Kahlon Pannu Waraich Malhotra Kapoor Khanna Chopra Arora Sethi "
        "Bhatia Ahluwalia Anand Kohli Suri Talwar Vohra Sachdeva Chadha Kalra Ahuja Juneja"),
    "bengali": (
        "Abhijit Anirban Arindam Arnab Debashish Debjani Dipankar Indrani Jayanta Koushik Madhumita "
        "Mitali Moumita Parthasarathi Payel Piyali Prosenjit Rituparna Sabyasachi Saikat Sanchita "
        "Sayantan Sharmistha Shreya Soumitra Sourav Subhankar Sudeshna Sukanya Supriyo Tanmoy "
        "Tapas Aparajita Kaushik Bidisha Chandrima Somnath Biswajit Swagata Ananya Rupankar",
        "Banerjee Chatterjee Mukherjee Ganguly Bhattacharya Chakraborty Sengupta Dasgupta Bose "
        "Basu Ghosh Ghoshal Mitra Majumdar Sarkar Saha Sanyal Lahiri Roychowdhury Biswas Mondal "
        "Halder Naskar Pramanik Dutta Nandi Pal Sen Kundu Laha Maity Jana Bagchi Goswami Adhikari"),
    "odia_assamese": (
        "Bikash Sasmita Subhashree Priyabrata Manas Soumya Lipika Debasis Smruti Jagannath "
        "Pratyush Ankita Bhabani Hiranya Pranjal Dhrubajyoti Jintu Mridul Nabanita Rituraj "
        "Bhaskarjyoti Parashmoni Himakshi Dimpi Gitartha Satyabrata Itishree Rojalin Chinmayee",
        "Mohanty Patnaik Mahapatra Sahoo Pradhan Behera Nayak Panigrahi Rath Satpathy Sarangi "
        "Barik Swain Jena Parida Bora Borah Saikia Gogoi Hazarika Baruah Kalita Deka Phukan "
        "Choudhury Mahanta Medhi Talukdar Bordoloi Konwar Chetia Rajkhowa"),
    "northeast": (
        "Lalremruata Lalthanzuala Vanlalruati Zothanpuii Malsawmi Lalnunmawia Temjen Imlisunup "
        "Arenla Moatoshi Vizolie Keneilhou Bijoy Ibomcha Thoibi Chaoba Sanatombi Tombi Bahnam "
        "Daphira Ibadahun Wanshan Tashi Pema Dorjee Karma Sonam Nima Tage Yumlam Marpu Akum",
        "Ralte Hnamte Chhangte Sailo Fanai Pachuau Jamir Longkumer Aier Angami Kikon Lotha "
        "Thoudam Laishram Ningthoujam Khumukcham Oinam Lyngdoh Kharkongor Marbaniang Nongrum "
        "Sangma Marak Momin Bhutia Lepcha Sherpa Tamang Gurung Thapa Subba Rai Debbarma Riang"),
    "marathi": (
        "Aniket Ashwini Atharva Chinmay Dattatray Gajanan Ketaki Mandar Manasi Mrunal Mugdha "
        "Omkar Prajakta Prasanna Rohini Sachit Sayali Shantanu Shrikant Siddhesh Snehal Sushant "
        "Tejaswini Vaishali Vaibhav Vinayak Yashodhan Pandurang Shubhangi Madhav Sharvari Tanaji",
        "Patil Deshmukh Deshpande Kulkarni Joglekar Gokhale Apte Sathe Bhosale Jadhav Shinde "
        "Gaikwad Pawar Chavan Kadam Sawant Mohite Nimbalkar Phadke Ranade Bapat Kelkar Tendulkar "
        "Dandekar Wagh Kamble Sonawane Thorat Mane Salunkhe Kshirsagar Waghmare Ingle"),
    "gujarati_sindhi": (
        "Bhavesh Chirag Darshan Dhaval Hardik Hetal Jignesh Kalpesh Komal Krunal Mayur Mehul "
        "Nirav Parth Rupal Jinal Foram Hiral Nimesh Paresh Tejas Vipul Dharmesh Alpesh Bhumika "
        "Devanshi Kinjal Maulik Sanket Urvashi Lachman Gopichand Mohini",
        "Patel Shah Mehta Desai Trivedi Vyas Pandya Raval Modi Parikh Sheth Doshi Kothari Sanghvi "
        "Vora Gandhi Chokshi Dalal Amin Solanki Parmar Vaghela Makwana Chudasama Gohil Jadeja "
        "Advani Lalwani Jethwani Mirchandani Kriplani Hingorani Motwani Keswani"),
    "tamil": (
        "Arul Balaji Bharathi Chitra Dhanalakshmi Elango Ezhil Ganesan Gomathi Ilango Janani "
        "Kalaiselvi Kannan Karthik Kayalvizhi Kumaresan Lakshmanan Malarvizhi Manikandan "
        "Muthukumar Nandhini Palanisamy Parameswari Periyasamy Prabhakaran Ramalingam Saravanan "
        "Selvaraj Senthil Sivakumar Subramanian Tamilselvi Thangaraj Udhayakumar Valarmathi "
        "Vijayalakshmi Yuvaraj Anbarasan Ponnusamy Rajeswari Murugesan Velmurugan Sathya",
        "Iyer Iyengar Pillai Mudaliar Chettiar Gounder Nadar Thevar Naicker Sundaram Krishnan "
        "Raghavan Natarajan Venkataraman Swaminathan Ramachandran Vaidyanathan Sankaran"),
    "telugu": (
        "Venkata Srinivas Lakshmi Sravani Harika Praveen Sai Teja Bhargavi Chaitanya Haritha "
        "Kalyan Mounika Nagarjuna Padmavathi Pavani Phanindra Ramakrishna Sirisha Sridevi "
        "Sudhakar Swapna Sandhya Siva Anusha Tirupathaiah Yellamma Narasimha Satyanarayana Divakar",
        "Reddy Naidu Chowdary Raju Varma Yerramsetti Kandala Vemuri Gunturu Tadepalli Nandamuri "
        "Koneru Alluri Penumatsa Devarakonda Mandava Kolluri Jonnalagadda Bhogaraju Sistla"),
    "kannada": (
        "Basavaraj Shivaraj Manjunath Girija Nagaraj Puttaswamy Raghavendra Shashikala Sowmya "
        "Chandrashekar Lohith Likhitha Chiranth Bhoomika Yashaswini Darshini Mallikarjun "
        "Veeresh Gangadhar Rudresh Sumalatha Poornima Ningappa Hanumantha Keerthana",
        "Gowda Hegde Shetty Bhat Rao Kamath Pai Shenoy Nayak Poojary Kulal Acharya Hiremath "
        "Patil Angadi Desai Kotian Alva Rai Adiga Urs Karanth Holla Upadhya Biradar"),
    "malayali": (
        "Anoop Arya Aswathy Athira Bijoy Deepu Dhanya Gokul Haritha Jayakrishnan Jithin Lekha "
        "Midhun Nimisha Nithya Rajeev Remya Sajeev Sarath Sreejith Sreelakshmi Sumesh Unnikrishnan "
        "Vineeth Vishnu Ajith Bindu Girisan Sindhu Praveena Raghunathan Amritha",
        "Nair Menon Kurup Panicker Warrier Namboothiri Kaimal Unnithan Pillai Marar Varma "
        "Pisharody Nambiar Poduval Thampi Kartha Achuthan Balakrishnan Gopinathan"),
    "muslim": (
        "Aamir Aasiya Adnan Afreen Ahmed Akram Aliya Amina Arif Asif Ayesha Faisal Farhan Farida "
        "Fatima Feroz Hamid Haseena Imran Irfan Javed Junaid Kausar Mehboob Mubeena Nadeem Nasreen "
        "Nazia Parveen Rafiq Rehana Rizwan Sabiha Sadiq Saima Salman Sameer Shabana Shahid "
        "Shamshad Sohail Tabassum Tanveer Waseem Yasmin Yusuf Zainab Zeeshan Zubair Ashraf "
        "Noushad Shihabudheen Mumtaz Rukhsar Iqbal",
        "Khan Ansari Qureshi Siddiqui Shaikh Pathan Mirza Baig Hashmi Rizvi Zaidi Naqvi Kazmi "
        "Farooqui Usmani Alvi Chishti Mansoori Saifi Idrisi Momin Kazi Mulla Inamdar Mujawar "
        "Rowther Marakkar Koya Haji Lone Bhat Wani Dar Mir Shah Gani Sofi Ahanger"),
    "christian": (
        "Alphonsa Anita Anthony Benny Cyril Daniel Elizabeth Francis George Grace Jacob Jaison "
        "Jibin Joby John Joseph Juliet Lijo Mary Mathew Merin Philomena Reena Rosamma Sebastian "
        "Shibu Sherin Stella Sunny Thomas Tresa Varghese Xavier Savio Melwyn Glenda Lourdes "
        "Clement Agnes Ignatius",
        "D'Souza D'Silva Fernandes Rodrigues Pereira Lobo Pinto Menezes Noronha Coutinho Mascarenhas "
        "Dias Gonsalves Monteiro Almeida Kurian Chacko Cherian Eapen Ittyerah Mathai Zachariah "
        "Ekka Tirkey Kujur Minz Toppo Lakra Kerketta Murmu Hembrom Soren Tudu Kisku Marandi"),
    "jain_parsi_other": (
        "Siddharth Mahavir Shreyans Anekant Hiral Kusum Cyrus Farzana Persis Zarine Jehangir "
        "Rustom Behram Freny Delnaz Kaizad Aspi Hormazd Sidharth Triveni Phoolmati Budhram",
        "Jain Jhaveri Nahar Bafna Surana Golechha Chordia Lodha Bothra Wadia Contractor "
        "Mistry Engineer Irani Daruwala Bharucha Cooper Sethna Kumbhar Lohar Oraon Munda Gond"),
}
# Common connectors shared by both splits (exempt from the disjointness rule).
SHARED = ["Kumar", "Singh", "Kaur", "Devi", "Bai", "Lal", "Ram", "Mohammed", "Abdul", "Syed",
          "Sheikh", "Mohd.", "Md."]
STEMS = ("Aman Anu Bhanu Chand Dev Dharm Gyan Har Indra Jag Jai Kamal Keshav Krish Lok Man Nar "
         "Om Prem Puran Raj Sat Sham Shiv Sur Tej Ved Vidya Vijay Yash Amrit Bal Bhag Dil Gur "
         "Hira Mohan Nand Pavit Ratan Sukh").split()
G_END = "esh endra jeet deep preet veer pal nath mani lata priya shree wati vardhan raj an".split()
F_STEM = ("Adi Bel Chik Dhal Gor Hal Jamb Kal Kor Loh Mad Nar Pim Rang Sav Tal Vad Bor Kes Mor "
          "Pol San Ugr Wad Yel Zar Nag Kot Bas Dev").split()
F_END = "kar wal wala pure gaonkar palli puram setty appa awat ani oria eri uru iya".split()


def _is_dev(token: str) -> bool:
    return hashlib.md5(token.lower().encode()).digest()[0] < 50  # about 20% of all tokens


def _pools(split: str) -> dict[str, tuple[list[str], list[str]]]:
    dev = split == "dev"

    def keep(names):
        return sorted({n for n in names if n not in SHARED and _is_dev(n) == dev})

    pools = {k: (keep(g.split()), keep(f.split())) for k, (g, f) in GROUPS.items()}
    pools["composed"] = (keep(s + e for s in STEMS for e in G_END),
                         keep(s + e for s in F_STEM for e in F_END))
    return pools


def _person(rng: random.Random, pools: dict) -> dict[str, str]:
    group = rng.choice(list(pools))
    givens, families = pools[group]
    first, other, last = rng.choice(givens), rng.choice(givens), rng.choice(families)
    a, b = rng.sample("ABCDEGHJKLMNPRSTVY", 2)
    dot = rng.choice([". ", ".", " "])
    ini = f"{a}{dot}{b}{'.' if '.' in dot else ''}"
    south = group in ("tamil", "telugu", "kannada", "malayali")
    mid = rng.choice(["Kumar", "Lal", "Ram", other])
    if group == "punjabi":
        mid = rng.choice(["Singh", "Kaur"])
    elif group == "muslim":
        mid = rng.choice(["Mohammed", "Abdul", "Syed", "Sheikh", "Mohd.", "Md."])
    forms = [f"{first} {last}"] * 6 + [first, f"{first} {other} {last}", f"{a}. {last}"]
    if group == "punjabi":
        forms += [f"{first} {mid}", f"{first} {mid} {last}"] * 3
    elif group == "muslim":
        forms += [f"{mid} {first}", f"{mid} {first} {last}", f"{first} {mid} {other} {last}"]
    else:
        forms += [f"{first} {mid} {last}", f"{first} {rng.choice(['Devi', 'Bai', 'Kumar'])}"]
    if south:
        forms += [f"{a}. {first}", f"{ini} {first}", f"{first} {a}", f"{first} {ini}"] * 3
        forms += [f"{last} {first} {other}", f"{last} {first} {other} {mid}"]
    full = rng.choice(forms)
    words = full.split()
    return {
        "P": full,
        "F": first if first in words else words[-1],
        "L": last if last in words else (first if first in words else words[-1]),
        "I": rng.choice([f"{a}.{b}.", f"{a}{b}{last[0]}", f"{first[0]}.{last[0]}."]),
    }


HONORIFICS = ["", "", "", "", "Mr. ", "Mrs. ", "Ms. ", "Shri ", "Smt. ", "Dr. ", "Sri ", "Kum. ",
              "Prof. ", "Er. ", "Adv. ", "CA ", "Col. ", "Mr ", "Thiru ", "Janab "]
SUFFIXES = [""] * 20 + [" ji", " garu", " sir", " madam", " (Retd.)", " (HR)", " (on leave)"]

FILL = {
    "city": "Pune|Kochi|Indore|Guwahati|Madurai|Nagpur|Surat|Jaipur|Ranchi|Mysuru|Vizag|Patna|"
            "Shillong|Bhubaneswar|Ludhiana|Hyderabad|Chennai|New Delhi|Navi Mumbai|Salem",
    "dept": "Accounts|Human Resources|Purchase|Stores|Quality Assurance|Projects|Legal|"
            "Administration|Information Technology|Maintenance|Dispatch|Fabrication",
    "role": "Senior Engineer|Draughtsman|Accounts Officer|Site Supervisor|Assistant Manager|"
            "Clerk Grade II|Team Lead|Consultant|Trainee|General Manager|Staff Nurse|Lecturer",
    "org": "Sunrise Infratech Pvt. Ltd.|National Institute of Technology|Blue Lotus Hospital|"
           "Deccan Steel Fabricators|the Municipal Corporation|Indian Overseas Bank|"
           "Kaveri Gramin Bank|Apex Logistics LLP|Zila Parishad Office|Green Valley Public School",
    "month": "January|February|March|April|May|June|July|August|September|October|November",
    "item": "MS angle 50x50x6|laptop charger|A4 paper reams|safety helmets|HSFG bolts M20|"
            "UPS battery|office chairs|welding electrodes|network switch|printer toner",
    "status": "Approved|Pending|On Hold|Rejected|Submitted|Under Review|Closed|N/A|Yes|Not Received",
}
# Named after people or capitalised, but not a person. {N} is replaced with a name token.
NAMED = [
    "{N} Nagar", "{N} Road", "{N} Marg", "{N} Chowk", "{N} Colony", "{N} Enterprises",
    "{N} & Sons", "{N} Brothers Traders", "{N} Industries Ltd.", "{N} Memorial Hospital",
    "{N} Vidyalaya", "{N} Institute of Management", "{N} Trust", "St. {N}'s School",
    "{N} Bhavan", "{N} Puram", "{N} Sweets", "{N} Constructions", "M/s {N} Associates",
    "{N} Stadium", "{N} University", "{N} Layout", "{N} Cross Street", "{N} Jayanti holiday",
]

TRAIN = """
To,
The Manager, {dept}
{org}, {city}

Subject: Request for leave

Respected Sir,
I, {H}{P:a}, working as {role}, request leave from {date} to {date} due to a family function at {named}. {H}{P:b} will handle my work during this period.

Thanking you,
Yours faithfully,
{P:a}
Emp Code: {num}
---
EMPLOYEE ATTENDANCE - {month} 2025
Sl | Name | Designation | Days
* {num} | {P} | {role} | {num}
Verified by: {P:v}, {dept}
Countersigned: ______
---
Name of Applicant : {P:a}
Father's Name     : {H}{P:b}
Mother's Name     : {H}{P:c}
Date of Birth     : {date}
Address           : H.No. {num}, {named}, {city} - {pin}
Mobile            : {phone}
Nationality       : Indian
Category          : General
Declaration: I hereby declare that the above particulars are true.
---
{Hi|Hello|Dear} {F:a},
Can you send the {item} quotation to {F:b} before {Friday|EOD|Monday}? {F:b} said the vendor from {named} is waiting. Also copy {P:c} on the mail.
Thanks,
{F:d}
---
[{time}] {F:a}: bro did {F:b} reach the site?
[{time}] {F:c}: not yet, stuck near {named}
[{time}] {F:a}: ok tell {L:d} sir the {item} is delayed
[{time}] {F:c}: will do. {F:b} has the challan
[{time}] {F:a}: fine
---
OFFER OF EMPLOYMENT
Ref: {org}/HR/{num}                                   Date: {date}

Dear {H}{F:a},
We are pleased to offer you the position of {role} at our {city} office. Your annual CTC will be Rs. {amt}. You will report to {H}{P:b}, Head of {dept}. Please sign and return the duplicate copy.

For {org}
{P:c}
Authorised Signatory
---
MINUTES OF MEETING - {dept} Review
Venue: Conference Room, {named}
Present: {P:a} (Chair), {P:b}, {P:c}, {P:d}
Absent: {P:e}
1. {L:a} reviewed the pending {item} orders.
2. {F:b} to submit the revised budget by {date}.
3. {L:c} raised concerns about delays at {city}; {L:a} agreed to escalate.
Action owner: {I:b}
---
IN THE COURT OF THE CIVIL JUDGE, {city}
Suit No. {num} of 2024
{P:a}, aged {num} years, S/o {H}{P:b}, residing at {named}      ... Plaintiff
Versus
{P:c}, W/o {H}{P:d}, R/o {city}      ... Defendant
The plaintiff above named most respectfully submits that the defendant failed to repay Rs. {amt}. Witness {P:e} was present at the time of the agreement.
---
DISCHARGE SUMMARY
Patient Name: {H}{P:a}    Age/Sex: {num}/{M|F}
UHID: {num}
Consultant: Dr. {P:b}
Admitted on {date} with complaints of fever and body ache. {F:a} was treated with IV fluids and discharged in stable condition. Attendant: {P:c} (spouse). Review after one week at the OPD.
---
INVOICE No. {num}
Billed To: {P:a}, {named}, {city}
Description          Qty    Rate     Amount
{item}               {num}  {num}    {amt}
{item}               {num}  {num}    {amt}
GST 18% extra. Goods once sold will not be taken back.
Received by: {P:b}        Prepared by: {P:c}
---
From: {P:a}
To: {P:b}; {P:c}
Cc: accounts@example.com
Subject: Pending payment - {named}

Hi {F:b},
The payment of Rs. {amt} to {named} is still pending. {F:c} had confirmed it would be cleared last week. Please check with {H}{L:d} and revert.

Regards,
{F:a}
{role} | {dept}
---
SALARY SLIP for {month} 2025
Employee: {P:a}   ID: EMP{num}
Department: {dept}   Location: {city}
Basic {amt} | HRA {amt} | Conveyance {amt}
Provident Fund {amt} | Professional Tax {num}
Net Pay: Rs. {amt}
Nominee: {P:b}
This is a computer generated statement and needs no signature.
---
VISITOR REGISTER - {org}
Date | Visitor | To Meet | Time In | Purpose
* {date} | {P} | {P} | {time} | {Interview|Delivery|Audit|Personal}
---
NOTICE
All staff are informed that {H}{P:a} has been appointed as {role} of the {dept} department with effect from {date}. {H}{L:a} succeeds {H}{P:b}, who retires after {num} years of service. A farewell will be held at {named} on Friday.
By Order,
{P:c}
Registrar
---
RESUME
{P:a}
{phone} | {city}
Objective: To work as {role} in a reputed organisation.
Education: B.Com, {named}, 2019
Experience: {num} months at {named}. Handled GST filing and vendor reconciliation.
Skills: Tally, MS Excel, Tekla Structures
References: {H}{P:b}, {role}; {H}{P:c}, {org}
---
Complaint Ticket #{num}
Raised by: {P:a}     Assigned to: {P:b}     Status: {status}
Description: The system in the {dept} room is not booting since morning. {F:a} tried restarting twice.
Resolution note: {F:b} replaced the {item}. User confirmed. Closed by {I:b} on {date}.
---
RENT AGREEMENT
This agreement is made on {date} at {city} BETWEEN {H}{P:a} (hereinafter called the OWNER) AND {H}{P:b} (hereinafter called the TENANT). The OWNER lets out Flat No. {num} at {named} for a monthly rent of Rs. {amt}. The TENANT shall not sublet the premises.
Witnesses:
1. {P:c}
2. {P:d}
---
Birthday wishes this week!
* {F} - {num} {month} ({dept})
Please join us in the cafeteria near the {named} gate at 4 pm. Cake sponsored by {H}{L:z}.
---
CERTIFICATE
This is to certify that {H}{P:a}, {son|daughter} of {H}{P:b}, has successfully completed {num} days of training in Industrial Safety conducted at {org} from {date} to {date}. During this period {L:a}'s conduct was good.
Place: {city}                                  {P:c}
                                               Training Coordinator
---
Shift handover ({date}, night)
Crane no. 2 under maintenance, do not operate. {L:a} to follow up with the electrician. {F:b} completed marking of {num} beams; checking pending with {P:c}. {item} stock is low, informed {F:d}. No safety incidents reported. Handed over by {F:b} to {F:e}.
---
Dear Parent,
Your ward {P:a} of Class {num} has been absent from {date}. Kindly meet the class teacher {H}{P:b} at {named} on any working day. Fee dues of Rs. {amt} may be paid at the office counter.
Principal
{P:c}
---
Payment voucher
Paid to {P:a} the sum of Rupees {amt} only towards {travel|medical|fuel|courier} expenses.
Cash / Cheque No. {num}   Bank: {org}
Passed by {I:b}   Cashier {L:c}   Receiver's signature {F:a}
---
KYC update
Account holder: {P:a}
Joint holder: {P:b}
Guardian (if minor): {Not Applicable|Nil}
Nominee relationship: {Spouse|Son|Daughter|Mother}
Nominee: {P:c}
Branch: {named}, {city}. PAN and address proof verified against originals. Please update records before {date}.
""".split("---")

TRAIN_NEG = """
PURCHASE ORDER {num}
Vendor: {named}, {city}
* {num}. {item} - Qty {num} - Rs. {amt}
Delivery within {num} days at our Central Stores. Payment Terms: Net Thirty. Subject to {city} Jurisdiction.
---
SAFETY INSTRUCTIONS
Wear Helmet and Safety Shoes inside the Fabrication Bay. Smoking Is Strictly Prohibited. Report every Near Miss to the Safety Officer. Assembly Point is opposite {named}. Emergency exits must remain clear at all times. Visitors require a Gate Pass from the Security Desk.
---
The Annual General Meeting of {named} will be held on {date} at {named}, {city}. Agenda: adoption of Audited Accounts, appointment of Statutory Auditors, and any other business with the permission of the Chair. Members are requested to bring their Attendance Slip.
---
Quarterly Report - {dept}
Revenue from the {city} region grew {num}% over last {month}. Orders from {named} and {named} were delayed due to Monsoon flooding along the National Highway. Total spend: Rs. {amt}. Status: {status}. Next Review: {date}.
---
Route plan: Start from {named}, take {named} towards {city}, halt at {named}. Fuel at Bharat Petroleum, lunch near {named}. Return via Outer Ring Road before the Diwali rush. Vehicle: Tata Ace. Driver and helper to carry Original Permit.
""".split("---")

DEV = """
GRIEVANCE REDRESSAL FORM
Complainant >> {P:a}
Against >> {P:b}
Department >> {dept}
Details: On {date}, near {named}, the {item} issued to me was taken back without written notice. I spoke to {H}{L:b} twice but received no reply. My colleague {F:c} can confirm this.
Signature: {P:a}
---
*** DUTY ROSTER {month} ***
MON: {F:a}, {F:b}
TUE: {F:c}, {F:d}
WED: {F:a}, {F:e}
THU: {L:f}, {F:b}
Night in-charge: {H}{P:g}. Swap requests go to {F:h} two days in advance. Canteen near {named} stays closed on Sunday.
---
hey {F:a} its {F:b} here.. {F:c} told me u r handling the {item} order?? pls ask {L:d} to call me on {phone}, am at {named} till {time}. dont tell {F:e} yet ok
---
LEGAL NOTICE
Under instructions from my client {H}{P:a}, proprietor of {named}, I hereby call upon you, {H}{P:b}, to pay the outstanding sum of Rs. {amt} within fifteen days, failing which proceedings shall be initiated at {city}.
Sd/-
{P:c}, Advocate
Copy to: {P:d} (Guarantor)
---
INTERVIEW PANEL - {role}
Candidate                Panelist                 Result
* {P}        {P}        {status}
HR Coordinator on the day: {P:x}. Candidates report at {named} by {time}.
---
Condolence Message
With deep sorrow we inform the sudden demise of {H}{P:a}, father of our colleague {H}{P:b}, on {date}. {L:a} had served at {named} for {num} years. The cremation is at {city}. Our thoughts are with {F:b} and family.
- {P:c} and team, {dept}
---
Asset Handover Acknowledgement
I {P:a} (Emp {num}) received {item} serial {num} from {P:b}. I shall return it on separation.
Recd: {I:a}
Issued: {I:b}
Remarks: earlier user {F:c}; charger missing, informed {H}{L:d}.
---
Prescription | {named}
Dr. {P:a}, MBBS, MD
Pt: {P:a2}   {num} yrs   {date}
Rx Tab. Paracetamol 650 1-0-1 x 3 days; Cap. Pantoprazole 40 before breakfast. Plenty of fluids. {F:a2} to revisit if fever persists.
---
Vehicle Gate Pass
Driver: {P:a} | Vehicle: MH {num} | Material: {item} x {num}
Consignee: {named}, {city}
Authorised: {P:b} | Security: {L:c} | Out time: {time}
Returnable: {Yes|No}. Driver must carry this slip and produce it at the exit barrier.
---
Self Appraisal - {P:a}
Reviewer - {H}{P:b}
This year I closed {num} drawings and trained {F:c} and {F:d} on revision control. {H}{L:b} suggested I take up Tekla model checking. Next year I aim to lead the {city} project.
Reviewer comments: {F:a} is dependable; rating {num}/5.
""".split("---")

DEV_NEG = """
Circular No. {num}
The office will remain closed on account of {named}. Employees on Essential Services shall report as per Roster. Biometric Attendance resumes from {date}. This issues with the approval of the Competent Authority, {org}, {city}.
---
Stock Ledger :: Central Warehouse
* {date} :: {item} :: In {num} :: Out {num} :: {status}
Physical Verification pending for Racks near the Loading Dock. Supplier: {named}.
---
Tender Notice: Sealed bids are invited from registered Contractors for Road Widening from {named} to {named}, {city}. Earnest Money Deposit Rs. {amt}. Pre-Bid Meeting on {date}. The Executive Engineer reserves the right to reject any Bid.
""".split("---")

FILLERS = {
    "train": [
        "Please treat this as confidential.", "Kindly do the needful at the earliest.",
        "This is for your information and necessary action.", "Enclosed: copies as above.",
        "Ref our discussion at {named} last week.", "For queries contact the {dept} desk.",
        "Do not share this document outside the organisation.", "Page 1 of 1",
        "The same may be updated in the Records Register before {date}.",
    ],
    "dev": [
        "Scanned copy attached for reference.", "Errors and omissions excepted.",
        "Printed from the ERP Portal on {date}.", "File under {dept}, Folder {num}.",
        "Acknowledge receipt by return mail.", "Original retained at {named} office.",
    ],
}


def _value(key: str, rng: random.Random, pools: dict) -> str:
    if key == "named":
        givens, families = pools[rng.choice(list(pools))]
        return rng.choice(NAMED).replace("{N}", rng.choice(rng.choice([givens, families])))
    if key in FILL:
        return rng.choice(FILL[key].split("|"))
    if key == "date":
        sep = rng.choice("/-.")
        return f"{rng.randint(1, 28):02}{sep}{rng.randint(1, 12):02}{sep}{rng.randint(2019, 2026)}"
    if key == "time":
        return f"{rng.randint(8, 19):02}:{rng.randint(0, 59):02}"
    if key in ("num", "pin", "amt", "phone"):
        low, high = {"num": (1, 99), "pin": (10**5, 10**6 - 1), "amt": (500, 900000),
                     "phone": (0, 99999)}[key]
        n = rng.randint(low, high)
        return f"00000 {n:05}" if key == "phone" else f"{n:,}" if key == "amt" else str(n)
    raise KeyError(key)


def _render(template: str, rng: random.Random, pools: dict) -> tuple[str, list[tuple[int, int]]]:
    lines = []
    for line in template.strip("\n").split("\n"):
        if line.startswith("* "):  # anonymous {P}/{F} give a fresh person on every row
            lines += [line[2:]] * rng.randint(2, 6)
        else:
            lines.append(line)
    source = "\n".join(lines)
    people: dict[str, dict] = {}
    text, spans, pos = "", [], 0
    mention_upper = rng.random() < 0.08
    for match in re.finditer(r"\{([^{}]*)\}", source):
        text += source[pos : match.start()]
        pos = match.end()
        token = match[1]
        kind, _, key = token.partition(":")
        if kind in ("P", "F", "L", "I"):
            person = people.get(key) if key else None
            if person is None:
                person = _person(rng, pools)
                while any(person["P"] == p["P"] for p in people.values()):
                    person = _person(rng, pools)
                people[key or f"#{len(people)}"] = person
            name = person[kind].upper() if mention_upper else person[kind]
            spans.append((len(text), len(text) + len(name)))
            text += name
            if kind != "I":
                suffix = rng.choice(SUFFIXES)
                # a suffix must not split a possessive or a slash-joined token
                if not source.startswith("'", pos):
                    text += suffix
        elif token == "H":
            text += rng.choice(HONORIFICS)
        elif "|" in token:
            text += rng.choice(token.split("|"))
        else:
            text += _value(token, rng, pools)
    return text + source[pos:], spans


def generate(n_docs: int, seed: int, split: str) -> list[dict]:
    """Return n_docs labelled documents; train and dev share no names or templates."""
    if split not in ("train", "dev"):
        raise ValueError(f"split must be 'train' or 'dev', got {split!r}")
    rng = random.Random(f"{split}-{seed}")
    pools = _pools(split)
    templates, negatives = (TRAIN, TRAIN_NEG) if split == "train" else (DEV, DEV_NEG)
    docs = []
    while len(docs) < n_docs:
        template = rng.choice(negatives if rng.random() < 0.12 else templates)
        text, spans = _render(template, rng, pools)
        fillers = rng.sample(FILLERS[split], len(FILLERS[split]))
        target = rng.randint(30, 80)
        while fillers and len(text.split()) < target:  # appended, so offsets stay valid
            text += "\n" + _render(fillers.pop(), rng, pools)[0]
        if len(text.split()) > 200:
            continue
        # Layout and casing noise; every step preserves character offsets (ASCII only).
        roll = rng.random()
        if roll < 0.08:
            text = text.upper()
        elif roll < 0.15:
            text = text.lower()
        if rng.random() < 0.12:  # PDF/OCR style hard wrapping
            text = "".join("\n" if c == " " and rng.random() < 0.08 else c for c in text)
        docs.append({"text": text, "spans": spans})
    return docs


if __name__ == "__main__":
    train_pools, dev_pools = _pools("train"), _pools("dev")
    for name, pools in (("train", train_pools), ("dev", dev_pools)):
        assert all(g and f for g, f in pools.values()), f"empty {name} pool"

    def tokens(pools):
        return {n.lower() for pair in pools.values() for names in pair for n in names}

    assert not tokens(train_pools) & tokens(dev_pools)
    assert not set(TRAIN + TRAIN_NEG) & set(DEV + DEV_NEG)
    for split in ("train", "dev"):
        docs = generate(5000, 0, split)
        assert docs == generate(5000, 0, split)
        for doc in docs:
            for start, end in doc["spans"]:
                assert 0 <= start < end <= len(doc["text"])
                assert doc["text"][start:end] == doc["text"][start:end].strip()
        words = [len(d["text"].split()) for d in docs]
        pools = _pools(split)
        print(split, "templates", len(TRAIN + TRAIN_NEG if split == "train" else DEV + DEV_NEG),
              "given", len({n for g, _ in pools.values() for n in g}),
              "family", len({n for _, f in pools.values() for n in f}),
              "words", min(words), max(words),
              "no-name docs", sum(not d["spans"] for d in docs))
        for doc in docs[:3]:
            print("-" * 60, doc["text"], [doc["text"][s:e] for s, e in doc["spans"]], sep="\n")
